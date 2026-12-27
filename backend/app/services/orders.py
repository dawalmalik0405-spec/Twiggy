from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from ..order_schemas import Order, OrderPage, Preview, PreviewInput
from ..repositories.orders import Orders
from ..schemas import ProfileAddress
from .auth import Unauthorized
from .cart import CartError, CartService, changed

STEPS = (
    ("PLACED", 0),
    ("ACCEPTED", 10),
    ("PREPARING", 25),
    ("OUT_FOR_DELIVERY", 45),
    ("DELIVERED", 60),
)
CANCELLABLE = {"PLACED", "ACCEPTED"}


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def public_order(row):
    return Order(**row, id=row["_id"], can_cancel=row["status"] in CANCELLABLE)


def preview_result(record, token, stage):
    return Preview(
        **record["snapshot"]["summary"],
        confirmation_id=token,
        expires_at=record["expires_at"],
        requires_second=record["requires_second"],
        stage=stage,
    )


class OrderService:
    def __init__(self, orders: Orders, carts: CartService, speed: float):
        self.orders = orders
        self.carts = carts
        self.speed = speed

    async def _snapshot(self, customer, address_id, session=None):
        selected = address_id or customer["default_address_id"]
        user = {**customer, "default_address_id": selected}
        cart_id, view = await self.carts.checkout(user, session)
        row = next((a for a in user["addresses"] if a["id"] == selected), None)
        if not row or row["city"] != view.restaurant.city:
            raise CartError(
                "DELIVERY_LOCATION_UNAVAILABLE",
                f"Select a saved address in {view.restaurant.city}.",
            )
        address = ProfileAddress.model_validate(row)
        warnings = []
        if view.location_source == "city_center":
            warnings.append("Delivery estimate uses the city centre.")
        if view.budget > customer["budget"]:
            warnings.append(f"Temporary cart budget of ₹{view.budget} applies.")
        summary = {
            "restaurant_id": view.restaurant.id,
            "restaurant": view.restaurant.name,
            "address": f"{address.house}, {address.line}, {address.locality}, {address.city} {address.postal}",
            "items": [item.model_dump() for item in view.items],
            "subtotal": view.subtotal,
            "total": view.total,
            "eta_minutes": view.eta_minutes,
            "warnings": warnings,
        }
        return {
            "cart_id": cart_id,
            "version": view.version,
            "summary": summary,
            "address": address.model_dump(),
            "restaurant": view.restaurant.model_dump(),
            "default_address_id": customer["default_address_id"],
            "diet": customer["diet"],
            "allergens": sorted(customer["allergens"]),
            "budget": customer["budget"],
            "active_budget": view.budget,
        }

    async def preview(self, customer, body: PreviewInput):
        snapshot = await self._snapshot(customer, body.address_id)
        if body.version is not None and body.version != snapshot["version"]:
            raise changed()
        now = datetime.now(UTC)
        token = token_urlsafe(32)
        record = {
            "token_hash": digest(token),
            "user_id": customer["_id"],
            "snapshot": snapshot,
            "created_at": now,
            "expires_at": now + timedelta(minutes=5),
            "consumed_at": None,
            "stage": "review",
            "requires_second": snapshot["summary"]["total"] > 2000,
        }
        await self.orders.save_preview(record)
        return preview_result(record, token, "review")

    async def place(self, customer, token: str):
        uid = customer["_id"]

        async def commit(session):
            record = await self.orders.confirmation(uid, digest(token), session)
            if not record:
                raise CartError(
                    "INVALID_CONFIRMATION", "Request a fresh order preview."
                )
            if record["expires_at"] <= datetime.now(UTC):
                raise CartError("CONFIRMATION_EXPIRED", "Review your order again.")
            user = await self.orders.checkout_customer(uid, session)
            if not user:
                raise Unauthorized
            snapshot = record["snapshot"]
            current = await self._snapshot(user, snapshot["address"]["id"], session)
            if current != snapshot:
                raise changed()
            now = datetime.now(UTC)
            if current["summary"]["total"] > 2000 and record["stage"] != "second":
                second = token_urlsafe(32)
                fields = {
                    "stage": "second",
                    "token_hash": digest(second),
                    "first_approved_at": now,
                }
                if not await self.orders.transition(record, fields, session):
                    raise changed()
                return preview_result(record, second, "second")
            order_id = uuid4().hex
            fields = {"consumed_at": now, "order_id": order_id, "stage": "consumed"}
            if not await self.orders.transition(record, fields, session):
                raise changed()
            schedule = [
                {"status": status, "at": now + timedelta(seconds=seconds / self.speed)}
                for status, seconds in STEPS
            ]
            order = {
                "_id": order_id,
                "user_id": uid,
                "confirmation_ref": record["_id"],
                **snapshot["summary"],
                "delivery_address": snapshot["address"],
                "restaurant_snapshot": snapshot["restaurant"],
                "created_at": now,
                "updated_at": now,
                "status": "PLACED",
                "schedule": schedule,
                "history": schedule[:1],
            }
            if not await self.orders.insert_and_clear(order, snapshot, session):
                raise changed()
            return public_order(order)

        return await self.orders.transaction(commit)

    async def _owned(self, customer, order_id):
        row = await self.orders.get(customer["_id"], order_id)
        if not row:
            raise CartError("ORDER_NOT_FOUND", "Order not found.", 404)
        return row

    async def _advance(self, row, cancel=False, reason: str | None = None):
        # Derive missed events from the original schedule, even after a restart.
        while True:
            if row["status"] in {"CANCELLED", "DELIVERED"}:
                if cancel:
                    raise CartError(
                        "ORDER_NOT_CANCELLABLE",
                        "This order can no longer be cancelled.",
                    )
                return row
            now = datetime.now(UTC)
            history = [e for e in row["schedule"] if e["at"] <= now]
            if not history:
                history = row["history"]
            if cancel:
                if history[-1]["status"] not in CANCELLABLE:
                    raise CartError(
                        "ORDER_NOT_CANCELLABLE",
                        "Cancellation ends when preparation starts.",
                    )
                event = {"status": "CANCELLED", "at": now}
                if reason:
                    event["reason"] = reason
                history.append(event)
            elif len(history) <= len(row["history"]):
                return row
            updated = await self.orders.advance(
                row, history, cancel_before=row["schedule"][2]["at"] if cancel else None
            )
            if updated:
                return updated
            latest = await self.orders.get(row["user_id"], row["_id"])
            if not latest:
                raise CartError("ORDER_NOT_FOUND", "Order not found.", 404)
            if cancel and latest["status"] == row["status"]:
                raise CartError("ORDER_NOT_CANCELLABLE", "Cancellation window closed.")
            row = latest

    async def get(self, customer, order_id, cancel=False, reason: str | None = None):
        row = await self._owned(customer, order_id)
        return public_order(await self._advance(row, cancel, reason))

    async def history(self, customer, page, size, section):
        rows = await self.orders.history(customer["_id"], page, size, section)
        return OrderPage(
            orders=[public_order(await self._advance(r)) for r in rows[:size]],
            page=page,
            page_size=size,
            has_more=len(rows) > size,
        )

    async def reorder(self, customer, order_id, token):
        row = await self._owned(customer, order_id)
        return await self.carts.reorder(customer, row, token)
