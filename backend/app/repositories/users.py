from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError


class EmailTaken(Exception):
    pass


class Users:
    def __init__(self, db: AsyncDatabase):
        self.collection = db.users

    async def ensure_indexes(self):
        await self.collection.create_index("email", unique=True)

    async def by_email(self, email: str):
        return await self.collection.find_one(
            {"email": email, "account_type": "customer", "is_evaluation": {"$ne": True}}
        )

    async def by_id(self, user_id):
        return await self.collection.find_one(
            {"_id": user_id, "account_type": "customer"}, {"password_hash": 0}
        )

    async def insert(self, document: dict) -> str:
        try:
            result = await self.collection.insert_one(document)
        except DuplicateKeyError:
            # The unique index also protects concurrent registrations.
            raise EmailTaken from None
        return str(result.inserted_id)

    async def save_addresses(
        self, customer: dict, addresses: list, default_id: str | None
    ):
        # Compare both original fields so concurrent writes cannot lose an address.
        return await self.collection.find_one_and_update(
            {
                "_id": customer["_id"],
                "account_type": "customer",
                "addresses": {"$eq": customer["addresses"]},
                "default_address_id": customer["default_address_id"],
            },
            {
                "$set": {"addresses": addresses, "default_address_id": default_id},
                "$currentDate": {"updated_at": True},
            },
            projection={"addresses": 1, "default_address_id": 1, "_id": 0},
            return_document=ReturnDocument.AFTER,
        )

    async def update_profile(self, user_id, changes: dict):
        # Compute completeness against the current document, even for concurrent patches.
        fields = {key: {"$literal": value} for key, value in changes.items()}
        pipeline = [{"$set": {**fields, "updated_at": "$$NOW"}}]
        if "diet" in changes or "allergens" in changes:
            pipeline.append(
                {
                    "$set": {
                        "preferences_complete": {
                            "$and": [
                                {"$ne": ["$diet", None]},
                                {
                                    "$ifNull": [
                                        "$allergens_confirmed",
                                        "$preferences_complete",
                                    ]
                                },
                            ]
                        }
                    }
                }
            )
        try:
            return await self.collection.find_one_and_update(
                {"_id": user_id, "account_type": "customer"},
                pipeline,
                projection={"password_hash": 0},
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            raise EmailTaken from None
