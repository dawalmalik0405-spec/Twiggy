from collections import defaultdict
from typing import Literal, get_args

from ..repositories.restaurants import Restaurants
from ..restaurant_schemas import (
    CityList,
    DishPage,
    DishResult,
    MenuFilters,
    MenuPage,
    RestaurantDetails,
    RestaurantFilters,
    RestaurantInfo,
    RestaurantPage,
    RestaurantResult,
    SearchPage,
)
from ..schemas import City
from .delivery import delivery_point, travel
from .food_policy import allows_diet, eligible, restriction
from .meal_time import Period, meal_rank


class RestaurantMissing(Exception):
    pass


class DishMissing(Exception):
    pass


def matches_restaurant(row: dict, filters: RestaurantFilters) -> bool:
    return (
        (not filters.open_only or row["is_open"])
        and row["rating"] >= filters.min_rating
        and (filters.price_band is None or row["price_band"] == filters.price_band)
        and (
            not filters.cuisine
            or filters.cuisine.casefold() == row["cuisine"].casefold()
        )
    )


def matches_dish(dish: dict, filters: RestaurantFilters, travel_minutes: int) -> bool:
    # An explicit nonveg filter means meat dishes. A nonveg profile permits all types.
    if filters.diet in {"egg", "nonveg"}:
        if dish["veg_type"] != filters.diet:
            return False
    elif not allows_diet(dish, filters.diet):
        return False
    return (
        (not filters.veg or dish["veg_type"] == "veg")
        and (filters.max_price is None or dish["price"] <= filters.max_price)
        and (filters.spice_level is None or dish["spice_level"] == filters.spice_level)
        and (
            filters.max_eta is None
            or dish["prep_minutes"] + travel_minutes <= filters.max_eta
        )
        and not any(a in dish["allergens"] for a in filters.exclude_allergens)
    )


def sort_key(row: RestaurantResult, sort: str):
    return {
        "recommended": (not row.is_open, -row.rating, row.eta_minutes),
        "rating": (-row.rating,),
        "eta": (row.eta_minutes,),
        "distance": (row.distance_km,),
        "price_asc": (row.min_price,),
        "price_desc": (-row.max_price,),
    }[sort] + (row.id,)


def dish_result(dish, restaurant, minutes, customer):
    reason = restriction(dish, customer)
    if not restaurant.is_open and not reason:
        reason = "Restaurant is closed."
    return DishResult(
        **dish,
        restaurant=restaurant,
        eta_minutes=dish["prep_minutes"] + minutes,
        blocked_reason=reason,
    )


def dish_page(
    rows: list[DishResult],
    filters: RestaurantFilters,
    city,
    source,
    *,
    saved_ids: set[str] | None = None,
    meal_period: Period | None = None,
):
    def key(d: DishResult):
        if meal_period and filters.sort == "recommended":
            return (
                bool(d.blocked_reason),
                saved_ids is not None and d.id not in saved_ids,
                *meal_rank(d, meal_period),
            )
        return {
            "recommended": (
                bool(d.blocked_reason),
                saved_ids is not None and d.id not in saved_ids,
                -d.rating,
                d.eta_minutes,
            ),
            "rating": (-d.rating,),
            "price_asc": (d.price,),
            "price_desc": (-d.price,),
            "eta": (d.eta_minutes,),
            "distance": (d.restaurant.distance_km,),
        }[filters.sort] + (d.id,)

    rows.sort(key=key)
    start = (filters.page - 1) * filters.page_size
    return DishPage(
        city=city,
        location_source=source,
        total=len(rows),
        page=filters.page,
        page_size=filters.page_size,
        dishes=rows[start : start + filters.page_size],
    )


class RestaurantService:
    def __init__(self, repository: Restaurants, travel_kmph: float):
        self.repository = repository
        self.travel_kmph = travel_kmph

    async def cities(self) -> CityList:
        available = await self.repository.cities()
        return CityList(cities=[city for city in get_args(City) if city in available])

    async def _restaurant(self, customer, restaurant_id):
        row = await self.repository.by_id(restaurant_id)
        if not row:
            raise RestaurantMissing
        point, source = delivery_point(customer, row["city"])
        km, minutes = travel(point, row, self.travel_kmph)
        info = RestaurantDetails(
            **row, distance_km=round(km, 3), location_source=source, eta_minutes=None
        )
        return info, minutes

    async def dish(self, customer: dict, dish_id: str) -> DishResult:
        row = await self.repository.dish_by_id(dish_id)
        if not row:
            raise DishMissing
        info, minutes = await self._restaurant(customer, row["restaurant_id"])
        return dish_result(row, info, minutes, customer)

    async def menu(
        self, customer: dict, restaurant_id: str, filters: MenuFilters
    ) -> MenuPage:
        info, minutes = await self._restaurant(customer, restaurant_id)
        rows = []
        in_scope = (
            not filters.city or filters.city == info.city
        ) and matches_restaurant(
            info.model_dump(), filters.model_copy(update={"min_rating": 0})
        )
        async for dish in self.repository.dishes([restaurant_id]):
            if not in_scope or filters.q.casefold() not in dish["name"].casefold():
                continue
            if dish["rating"] < filters.min_rating or not matches_dish(
                dish, filters, minutes
            ):
                continue
            rows.append(dish_result(dish, info, minutes, customer))
        info.eta_minutes = min(
            (d.eta_minutes for d in rows if not d.blocked_reason), default=None
        )
        page = dish_page(rows, filters, info.city, info.location_source)
        return MenuPage(**page.model_dump(), restaurant=info)

    async def details(self, customer: dict, restaurant_id: str) -> RestaurantDetails:
        menu = await self.menu(customer, restaurant_id, MenuFilters(page_size=1))
        return menu.restaurant

    async def search(
        self,
        customer: dict,
        filters: RestaurantFilters,
        *,
        mode: Literal["restaurants", "combined", "dishes"] = "restaurants",
        saved_ids: set[str] | None = None,
        meal_period: Period | None = None,
    ) -> RestaurantPage | SearchPage | DishPage:
        city = filters.city or customer["preferred_city"]
        point, source = delivery_point(customer, city)
        rows = await self.repository.in_city(city)
        restaurant_filters = (
            filters.model_copy(update={"min_rating": 0})
            if mode == "dishes"
            else filters
        )
        candidates = {
            r["id"]: r for r in rows if matches_restaurant(r, restaurant_filters)
        }
        journeys = {
            key: travel(point, row, self.travel_kmph) for key, row in candidates.items()
        }
        query = filters.q.casefold()
        direct = {
            key
            for key, row in candidates.items()
            if any(
                query in row[field].casefold() for field in ("name", "cuisine", "city")
            )
        }
        matches = defaultdict(list)
        if candidates:
            async for dish in self.repository.dishes(list(candidates)):
                key = dish["restaurant_id"]
                if (
                    saved_ids is not None
                    and key not in saved_ids
                    and dish["id"] not in saved_ids
                ):
                    continue
                if key not in direct and query not in dish["name"].casefold():
                    continue
                if mode == "dishes" and dish["rating"] < filters.min_rating:
                    continue
                if eligible(dish, customer) and matches_dish(
                    dish, filters, journeys[key][1]
                ):
                    matches[key].append(dish)

        results = []
        dish_rows = []
        for key, dishes in matches.items():
            km, minutes = journeys[key]
            if mode != "restaurants":
                info = RestaurantInfo(**candidates[key], distance_km=round(km, 3))
                dish_rows.extend(
                    dish_result(d, info, minutes, customer) for d in dishes
                )
            if mode == "dishes":
                continue
            cheapest = min(dishes, key=lambda d: (d["price"], d["name"]))
            results.append(
                RestaurantResult(
                    **candidates[key],
                    distance_km=round(km, 3),
                    eta_minutes=minutes + min(d["prep_minutes"] for d in dishes),
                    min_price=cheapest["price"],
                    max_price=max(d["price"] for d in dishes),
                    cheapest_dish=cheapest["name"],
                    matching_dishes=len(dishes),
                )
            )
        if mode == "dishes":
            return dish_page(dish_rows, filters, city, source)
        results.sort(key=lambda row: sort_key(row, filters.sort))
        start = (filters.page - 1) * filters.page_size
        page = RestaurantPage(
            city=city,
            location_source=source,
            cuisines=sorted({r["cuisine"] for r in rows}),
            restaurants=results[start : start + filters.page_size],
            total=len(results),
            page=filters.page,
            page_size=filters.page_size,
        )
        if mode == "combined":
            items = dish_page(
                dish_rows,
                filters,
                city,
                source,
                saved_ids=saved_ids,
                meal_period=meal_period,
            )
            return SearchPage(
                **page.model_dump(), dishes=items.dishes, dish_total=items.total
            )
        return page
