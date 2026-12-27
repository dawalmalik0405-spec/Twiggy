from typing import ClassVar

from pymongo.asynchronous.database import AsyncDatabase


class Restaurants:
    def __init__(self, db: AsyncDatabase):
        self.db = db

    async def cities(self) -> list[str]:
        return await self.db.restaurants.distinct("city")

    async def in_city(self, city: str) -> list[dict]:
        return await self._restaurants({"city": city}).to_list()

    async def by_id(self, restaurant_id: str, session=None):
        rows = await self._restaurants({"id": restaurant_id}, session).to_list(length=1)
        return rows[0] if rows else None

    async def by_ids(self, ids: list[str]) -> list[dict]:
        return await self._restaurants({"id": {"$in": ids}}).to_list()

    def _restaurants(self, query, session=None):
        # Never include free-form restaurant descriptions in search results.
        fields = {
            "_id": 0,
            "id": 1,
            "name": 1,
            "city": 1,
            "cuisine": 1,
            "lat": 1,
            "lng": 1,
            "is_open": 1,
            "open_hours": 1,
            "rating": 1,
            "price_band": 1,
        }
        return self.db.restaurants.find(query, fields, session=session)

    async def dishes(self, restaurant_ids: list[str]):
        query = {"restaurant_id": {"$in": restaurant_ids}}
        async for dish in self.db.dishes.find(query, self.dish_fields):
            yield dish

    async def dish_by_id(self, dish_id: str):
        return await self.db.dishes.find_one({"id": dish_id}, self.dish_fields)

    async def dishes_by_id(self, ids: list[str], session=None) -> dict[str, dict]:
        cursor = self.db.dishes.find(
            {"id": {"$in": ids}}, self.dish_fields, session=session
        )
        return {row["id"]: row async for row in cursor}

    dish_fields: ClassVar[dict[str, int]] = {
        "_id": 0,
        "id": 1,
        "rating": 1,
        "restaurant_id": 1,
        "name": 1,
        "price": 1,
        "veg_type": 1,
        "jain_friendly": 1,
        "allergens": 1,
        "spice_level": 1,
        "prep_minutes": 1,
    }
