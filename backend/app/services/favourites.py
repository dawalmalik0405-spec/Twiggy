from ..favourite_schemas import FavouriteList, FavouriteState
from ..repositories.favourites import Favourites
from ..repositories.restaurants import Restaurants
from ..restaurant_schemas import RestaurantInfo
from .delivery import delivery_point, travel
from .restaurants import DishMissing, RestaurantMissing, dish_result


class FavouriteService:
    def __init__(self, favourites: Favourites, catalogue: Restaurants, speed: float):
        self.favourites = favourites
        self.catalogue = catalogue
        self.speed = speed

    async def save(self, customer: dict, item_id: str) -> FavouriteState:
        if item_id.startswith("D"):
            dish = await self.catalogue.dish_by_id(item_id)
            if not dish:
                raise DishMissing
            restaurant_id = dish["restaurant_id"]
        else:
            restaurant_id = item_id
        if not await self.catalogue.by_id(restaurant_id):
            raise RestaurantMissing
        await self.favourites.save(customer["_id"], item_id)
        return FavouriteState(favourite_id=item_id, saved=True)

    async def remove(self, customer: dict, item_id: str) -> FavouriteState:
        # Allow removal even when an item has disappeared from the catalogue.
        await self.favourites.remove(customer["_id"], item_id)
        return FavouriteState(favourite_id=item_id, saved=False)

    async def saved_ids(self, customer: dict) -> set[str]:
        return set(await self.favourites.item_ids(customer["_id"]))

    async def list_saved(self, customer: dict) -> FavouriteList:
        ids = await self.favourites.item_ids(customer["_id"])
        result = FavouriteList(restaurants=[], dishes=[], unavailable_ids=[])
        if not ids:
            return result

        # A saved dish needs its parent restaurant even when that restaurant isn't saved.
        dish_ids = [key for key in ids if key.startswith("D")]
        dishes = await self.catalogue.dishes_by_id(dish_ids) if dish_ids else {}
        restaurant_ids = {key for key in ids if key.startswith("R")}
        restaurant_ids.update(d["restaurant_id"] for d in dishes.values())
        restaurants = {}
        for row in await self.catalogue.by_ids(list(restaurant_ids)):
            point, _ = delivery_point(customer, row["city"])
            distance, minutes = travel(point, row, self.speed)
            info = RestaurantInfo(**row, distance_km=round(distance, 3))
            restaurants[info.id] = (info, minutes)

        for key in ids:
            dish = dishes.get(key)
            if key in restaurants:
                result.restaurants.append(restaurants[key][0])
            elif dish and dish["restaurant_id"] in restaurants:
                info, minutes = restaurants[dish["restaurant_id"]]
                result.dishes.append(dish_result(dish, info, minutes, customer))
            else:
                result.unavailable_ids.append(key)
        return result
