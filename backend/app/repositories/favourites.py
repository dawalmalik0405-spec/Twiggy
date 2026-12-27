from datetime import UTC, datetime

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError


class Favourites:
    def __init__(self, db: AsyncDatabase):
        self.collection = db.favourites

    async def ensure_indexes(self):
        await self.collection.create_index(
            [("user_id", 1), ("item_id", 1)], unique=True
        )

    async def save(self, user_id, item_id: str):
        key = {"user_id": user_id, "item_id": item_id}
        try:
            await self.collection.update_one(
                key, {"$setOnInsert": {"created_at": datetime.now(UTC)}}, upsert=True
            )
        except DuplicateKeyError:
            # Two simultaneous saves of the same favourite have the same outcome.
            if not await self.collection.find_one(key, {"_id": 1}):
                raise

    async def remove(self, user_id, item_id: str):
        await self.collection.delete_one({"user_id": user_id, "item_id": item_id})

    async def item_ids(self, user_id) -> list[str]:
        cursor = self.collection.find(
            {"user_id": user_id}, {"_id": 0, "item_id": 1}
        ).sort("_id", -1)
        return [row["item_id"] async for row in cursor]
