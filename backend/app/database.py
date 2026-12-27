from contextlib import asynccontextmanager

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from .config import DatabaseSettings
from .repositories.users import Users


@asynccontextmanager
async def connect(settings: DatabaseSettings):
    uri = settings.mongodb_uri.get_secret_value()
    password = settings.mongodb_password.get_secret_value()
    if (
        uri.startswith("mongodb+srv://")
        and not password
        and ":" not in uri.split("//")[1].split("@")[0]
    ):
        raise ValueError("Set MONGODB_PASSWORD in the project .env file.")
    # Pass the password separately so special characters do not change the URI.
    credentials = {"password": password} if password else {}
    async with AsyncMongoClient(
        uri, tz_aware=True, serverSelectionTimeoutMS=12000, **credentials
    ) as client:
        db = client[settings.mongodb_database]
        await db.command("ping")
        yield db


async def create_indexes(db: AsyncDatabase):
    # MongoDB creates a missing collection when its first index is built.
    await Users(db).ensure_indexes()
    await db.restaurants.create_index("id", unique=True)
    await db.restaurants.create_index([("city", 1), ("is_open", 1), ("cuisine", 1)])
    await db.restaurants.create_index("cuisine")
    await db.restaurants.create_index([("location", "2dsphere")])
    await db.dishes.create_index("id", unique=True)
    await db.dishes.create_index([("restaurant_id", 1), ("veg_type", 1), ("price", 1)])
    await db.dishes.create_index([("name", "text")])
    await db.carts.create_index("user_id", unique=True)
    await db.orders.create_index([("user_id", 1), ("created_at", -1)])
    await db.orders.create_index("confirmation_ref", unique=True)
    await db.confirmations.create_index("token_hash", unique=True)
    await db.sessions.create_index("token_hash", unique=True)
    for collection in (db.confirmations, db.sessions):
        await collection.create_index("expires_at", expireAfterSeconds=0)
    await db.favourites.create_index([("user_id", 1), ("item_id", 1)], unique=True)
