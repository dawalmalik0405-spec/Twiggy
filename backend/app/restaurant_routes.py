from typing import Annotated

from fastapi import Depends, Query, Request

from .auth_routes import current_customer
from .restaurant_schemas import (
    CityList,
    DishPage,
    DishResult,
    MenuFilters,
    MenuPage,
    RestaurantDetails,
    RestaurantFilters,
    RestaurantPage,
    SearchPage,
)

Customer = Annotated[dict, Depends(current_customer)]
Filters = Annotated[RestaurantFilters, Query()]


async def list_cities(request: Request, customer: Customer) -> CityList:
    return await request.app.state.restaurants.cities()


async def list_restaurants(
    request: Request,
    filters: Filters,
    customer: Customer,
) -> RestaurantPage:
    """Find restaurants with at least one dish meeting every active constraint."""
    return await request.app.state.restaurants.search(customer, filters)


async def restaurant_details(
    restaurant_id: str, request: Request, customer: Customer
) -> RestaurantDetails:
    return await request.app.state.restaurants.details(customer, restaurant_id)


async def restaurant_menu(
    restaurant_id: str,
    request: Request,
    customer: Customer,
    filters: Annotated[MenuFilters, Query()],
) -> MenuPage:
    """Show menu items and explain any restrictions on ordering."""
    return await request.app.state.restaurants.menu(customer, restaurant_id, filters)


async def search(request: Request, customer: Customer, filters: Filters) -> SearchPage:
    return await request.app.state.restaurants.search(
        customer, filters, mode="combined"
    )


async def list_dishes(
    request: Request, customer: Customer, filters: Filters
) -> DishPage:
    return await request.app.state.restaurants.search(customer, filters, mode="dishes")


async def dish_details(
    dish_id: str, request: Request, customer: Customer
) -> DishResult:
    return await request.app.state.restaurants.dish(customer, dish_id)
