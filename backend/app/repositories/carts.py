from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError


class Carts:
    def __init__(self, db: AsyncDatabase):
        self.collection = db.carts

    async def ensure_indexes(self):
        await self.collection.create_index("user_id", unique=True)

    async def read(self, user_id, session=None):
        return await self.collection.find_one(
            {"user_id": user_id}, session=session
        ) or {
            "version": 0,
            "items": {},
            "restaurant_id": None,
        }

    async def save(self, user_id, version: int, changes: dict) -> bool:
        # Only the first write may insert. A clear keeps the version monotonic.
        try:
            result = await self.collection.update_one(
                {"user_id": user_id, "version": version},
                [
                    {
                        "$set": {
                            "created_at": {"$ifNull": ["$created_at", "$$NOW"]},
                            "updated_at": "$$NOW",
                            "version": version + 1,
                            **{
                                key: {"$literal": value}
                                for key, value in changes.items()
                            },
                        }
                    }
                ],
                upsert=version == 0,
            )
        except DuplicateKeyError:
            return False
        return bool(result.matched_count or result.upserted_id is not None)
