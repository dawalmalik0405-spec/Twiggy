from datetime import UTC, datetime

from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern


class Orders:
    def __init__(self, db: AsyncDatabase):
        self.db = db

    async def ensure_indexes(self):
        await self.db.orders.create_index([("user_id", 1), ("created_at", -1)])
        await self.db.orders.create_index("confirmation_ref", unique=True)
        await self.db.confirmations.create_index("token_hash", unique=True)
        await self.db.confirmations.create_index("expires_at", expireAfterSeconds=0)

    async def transaction(self, callback):
        async with self.db.client.start_session() as session:
            return await session.with_transaction(
                callback,
                read_concern=ReadConcern("snapshot"),
                write_concern=WriteConcern("majority"),
            )

    async def save_preview(self, record):
        await self.db.confirmations.insert_one(record)

    async def confirmation(self, user_id, digest, session):
        return await self.db.confirmations.find_one(
            {"user_id": user_id, "token_hash": digest, "consumed_at": None},
            session=session,
        )

    async def checkout_customer(self, user_id, session):
        # Take a write lock so a racing profile/address edit triggers a transaction retry.
        return await self.db.users.find_one_and_update(
            {"_id": user_id, "account_type": "customer"},
            {"$inc": {"checkout_revision": 1}},
            projection={"password_hash": 0},
            session=session,
        )

    async def transition(self, record, fields, session):
        result = await self.db.confirmations.update_one(
            {
                "_id": record["_id"],
                "user_id": record["user_id"],
                "token_hash": record["token_hash"],
                "consumed_at": None,
                "expires_at": {"$gt": datetime.now(UTC)},
            },
            {"$set": fields},
            session=session,
        )
        return result.matched_count == 1

    async def insert_and_clear(self, order, snapshot, session):
        result = await self.db.carts.update_one(
            {
                "_id": snapshot["cart_id"],
                "user_id": order["user_id"],
                "version": snapshot["version"],
            },
            {
                "$set": {
                    "items": {},
                    "restaurant_id": None,
                    "approved_total": None,
                    "base_budget": None,
                },
                "$inc": {"version": 1},
                "$currentDate": {"updated_at": True},
            },
            session=session,
        )
        if not result.matched_count:
            return False
        await self.db.orders.insert_one(order, session=session)
        return True

    async def get(self, user_id, order_id):
        return await self.db.orders.find_one({"user_id": user_id, "_id": order_id})

    async def history(self, user_id, page, size, section):
        match = {"user_id": user_id}
        if section == "cancelled":
            match["status"] = "CANCELLED"
        elif section in {"active", "delivered"}:
            # Include completed deliveries even before the first read after a restart.
            match["status"] = {"$ne": "CANCELLED"}
            comparison = "$gt" if section == "active" else "$lte"
            match["schedule.4.at"] = {comparison: datetime.now(UTC)}
        return await (
            self.db.orders.find(match)
            .sort([("created_at", -1), ("_id", -1)])
            .skip((page - 1) * size)
            .limit(size + 1)
            .to_list()
        )

    async def advance(self, order, history, *, cancel_before=None):
        match = {
            "_id": order["_id"],
            "user_id": order["user_id"],
            "status": order["status"],
        }
        if cancel_before is not None:
            match["$expr"] = {"$lt": ["$$NOW", cancel_before]}
        event = history[-1]
        return await self.db.orders.find_one_and_update(
            match,
            {
                "$set": {
                    "history": history,
                    "status": event["status"],
                    "updated_at": event["at"],
                }
            },
            return_document=ReturnDocument.AFTER,
        )
