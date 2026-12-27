from time import time

import jwt

from ..cart_schemas import CartChange, CartLine, CartView, CartWarning
from ..config import WebSettings
from ..repositories.carts import Carts
from ..repositories.restaurants import Restaurants
from ..restaurant_schemas import RestaurantInfo
from .delivery import delivery_point, travel
from .food_policy import restriction
from .restaurants import DishMissing, RestaurantMissing


class CartError(Exception):
    def __init__(self, code: str, message: str, status: int = 409, **details):
        self.status = status
        self.warning = CartWarning(code=code, message=message, **details)


def changed():
    return CartError("CART_CHANGED", "Your cart changed. Review it and try again.")


class CartService:
    def __init__(self, carts: Carts, catalogue: Restaurants, settings: WebSettings):
        self.carts = carts
        self.catalogue = catalogue
        self.settings = settings

    async def _load(self, customer, version):
        cart = await self.carts.read(customer["_id"])
        if version is not None and version != cart["version"]:
            raise changed()
        return cart

    async def view(self, customer: dict) -> CartView:
        cart = await self._load(customer, None)
        return await self._quote(customer, cart, cart["items"])

    async def _quote(self, customer, cart, items, session=None) -> CartView:
        budget = customer["budget"]
        result = CartView(version=cart["version"], budget=budget, remaining=budget)
        if not items:
            return result
        dishes = await self.catalogue.dishes_by_id(list(items), session)
        sources = {}
        journeys = {}
        eta = 0
        for key, quantity in items.items():
            dish = dishes.get(key)
            if not dish:
                raise DishMissing
            rid = dish["restaurant_id"]
            if rid not in sources:
                restaurant = await self.catalogue.by_id(rid, session)
                if not restaurant:
                    raise RestaurantMissing
                if result.restaurant and result.restaurant.city != restaurant["city"]:
                    raise CartError(
                        "CITY_MISMATCH",
                        "Choose dishes from the same delivery city. Your cart is unchanged.",
                    )
                point, source = delivery_point(customer, restaurant["city"])
                km, journeys[rid] = travel(point, restaurant, self.settings.travel_kmph)
                sources[rid] = RestaurantInfo(**restaurant, distance_km=round(km, 3))
                if result.restaurant is None:
                    result.restaurant = sources[rid]
                    result.location_source = source
            eta = max(eta, dish["prep_minutes"] + journeys[rid])
            result.items.append(
                CartLine(
                    **dish,
                    restaurant_name=sources[rid].name,
                    quantity=quantity,
                    line_total=quantity * dish["price"],
                    blocked_reason=restriction(dish, customer),
                )
            )
        result.total = result.subtotal = sum(item.line_total for item in result.items)
        # Parallel deliveries share one checkout. Keep the legacy summary ID stable.
        result.restaurant = result.restaurant.model_copy(
            update={
                "name": " + ".join(r.name for r in sources.values()),
                "is_open": all(r.is_open for r in sources.values()),
            }
        )
        if result.restaurant.is_open:
            result.eta_minutes = eta
        if (
            cart.get("base_budget") == budget
            and items == cart["items"]
            and result.total == cart.get("approved_total")
        ):
            result.budget = result.total
        result.remaining = result.budget - result.total
        result.requires_second_confirmation = result.total > 2000
        return result

    def _approve(self, customer, view, token, replacing):
        over = view.remaining < 0
        if not replacing and not over and not token:
            return
        # This short-lived approval only authorizes this particular cart edit.
        scope = {
            "aud": "twiggy-cart",
            "sub": str(customer["_id"]),
            "version": view.version,
            "restaurant": view.restaurant.id,
            "lines": [[d.id, d.quantity, d.price] for d in view.items],
            "budget": view.budget,
            "replace": replacing,
        }
        key = self.settings.jwt_secret.get_secret_value()
        if token:
            try:
                claims = jwt.decode(
                    token,
                    key,
                    algorithms=["HS256"],
                    audience="twiggy-cart",
                    options={"require": ["exp"]},
                )
            except jwt.InvalidTokenError:
                raise changed() from None
            if all(claims.get(k) == v for k, v in scope.items()):
                return
            raise changed()
        message = []
        if replacing:
            message.append(
                f"Replace your entire cart with items from {view.restaurant.name}?"
            )
        if over:
            message.append(
                f"Raise the budget from ₹{view.budget} to ₹{view.total} for this cart only?"
            )
        raise CartError(
            "RESTAURANT_CONFLICT" if replacing else "BUDGET_EXCEEDED",
            " ".join(message),
            proposed_total=view.total,
            budget=view.budget,
            replaces_cart=replacing,
            approval_token=jwt.encode(
                {**scope, "exp": int(time()) + 300}, key, algorithm="HS256"
            ),
        )

    async def _save(self, customer, view):
        changes = {
            "restaurant_id": view.restaurant.id if view.restaurant else None,
            "items": {item.id: item.quantity for item in view.items},
            "base_budget": customer["budget"],
            "approved_total": view.budget if view.budget > customer["budget"] else None,
        }
        if not await self.carts.save(customer["_id"], view.version, changes):
            raise changed()
        view.version += 1
        return view

    async def change(
        self, customer: dict, dish_id: str, body: CartChange, *, add: bool
    ) -> CartView:
        cart = await self._load(customer, body.version)
        previous = cart["items"].get(dish_id, 0)
        if not add and not previous:
            raise CartError("ITEM_NOT_FOUND", "Dish is not in your cart.", 404)
        quantity = body.quantity + previous if add else body.quantity
        if quantity > 20:
            raise CartError("QUANTITY_LIMIT", "Maximum 20 of each dish.", 422)
        items = dict(cart["items"])
        items[dish_id] = quantity
        view = await self._quote(customer, cart, items)
        # Always allow customers to reduce a quantity after a preference change.
        if quantity < previous:
            if body.approval_token:
                raise changed()
            return await self._save(customer, view)
        return await self._commit_change(
            customer, view, body.approval_token, False, body.max_total
        )

    async def replace(
        self, customer: dict, dish_id: str, replacement_id: str, body: CartChange
    ) -> CartView:
        """Validate the entire proposed swap before one version-checked write."""
        cart = await self._load(customer, body.version)
        if dish_id not in cart["items"]:
            raise CartError("ITEM_NOT_FOUND", "Dish is not in your cart.", 404)
        if dish_id == replacement_id:
            raise CartError("INVALID_REPLACEMENT", "Choose a different dish.")
        items = dict(cart["items"])
        del items[dish_id]
        items[replacement_id] = items.get(replacement_id, 0) + body.quantity
        if items[replacement_id] > 20:
            raise CartError("QUANTITY_LIMIT", "Maximum 20 of each dish.", 422)
        view = await self._quote(customer, cart, items)
        return await self._commit_change(
            customer, view, body.approval_token, False, body.max_total
        )

    @staticmethod
    def validate(customer, view):
        if not view.restaurant:
            raise CartError("CART_EMPTY", "Add dishes before checkout.")
        if not view.restaurant.is_open:
            raise CartError("RESTAURANT_CLOSED", "This restaurant is closed.")
        for line in view.items:
            if line.blocked_reason:
                code = (
                    "ALLERGEN_CONFLICT"
                    if set(line.allergens).intersection(
                        [*customer["allergens"], *customer.get("chat_allergens", ())]
                    )
                    else "DIET_VIOLATION"
                )
                raise CartError(code, f"{line.name}: {line.blocked_reason}")

    async def _commit_change(self, customer, view, token, replacing, max_total=None):
        self.validate(customer, view)
        # A chat limit may tighten, but never increase, the account's budget.
        proposal = view
        if max_total is not None and max_total < view.budget:
            proposal = view.model_copy(
                update={"budget": max_total, "remaining": max_total - view.total}
            )
        self._approve(customer, proposal, token, replacing)
        if view.remaining < 0:
            view.budget = view.total
            view.remaining = 0
        return await self._save(customer, view)

    async def reorder(self, customer, order, token):
        cart = await self._load(customer, None)
        items = {line["id"]: line["quantity"] for line in order["items"]}
        view = await self._quote(customer, cart, items)
        return await self._commit_change(customer, view, token, bool(cart["items"]))

    async def checkout(self, customer, session=None):
        cart = await self.carts.read(customer["_id"], session)
        view = await self._quote(customer, cart, cart["items"], session)
        self.validate(customer, view)
        if view.remaining < 0:
            raise CartError("BUDGET_EXCEEDED", "Review the budget in your cart.")
        return cart["_id"], view

    async def remove(
        self, customer: dict, version: int | None, dish_id: str | None = None
    ) -> CartView:
        cart = await self._load(customer, version)
        items = dict(cart["items"])
        if dish_id is None:
            items.clear()
        elif items.pop(dish_id, None) is None:
            raise CartError("ITEM_NOT_FOUND", "Dish is not in your cart.", 404)
        view = await self._quote(customer, cart, items)
        return await self._save(customer, view)
