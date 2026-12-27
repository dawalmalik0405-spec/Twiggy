from datetime import UTC, datetime
from hashlib import sha256

from pymongo.asynchronous.database import AsyncDatabase


def fingerprint(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class Sessions:
    def __init__(self, db: AsyncDatabase):
        self.collection = db.sessions

    async def ensure_indexes(self):
        await self.collection.create_index("token_hash", unique=True)
        await self.collection.create_index("expires_at", expireAfterSeconds=0)

    async def create(self, user_id, token: str, expiry: datetime):
        record = {
            "user_id": user_id,
            "token_hash": fingerprint(token),
            "created_at": datetime.now(UTC),
            "expires_at": expiry,
        }
        await self.collection.insert_one(record)
        return record

    async def rotate(self, old: str, new: str):
        # Only one request can replace the current token. Keep absolute expiry.
        return await self.collection.find_one_and_update(
            {"token_hash": fingerprint(old), "expires_at": {"$gt": datetime.now(UTC)}},
            {"$set": {"token_hash": fingerprint(new)}},
        )

    async def active(self, session_id, user_id):
        return await self.collection.find_one(
            {
                "_id": session_id,
                "user_id": user_id,
                "expires_at": {"$gt": datetime.now(UTC)},
            },
            {"_id": 1},
        )

    async def revoke(self, token: str):
        await self.collection.delete_one({"token_hash": fingerprint(token)})
