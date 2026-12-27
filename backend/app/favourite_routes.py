from typing import Annotated

from fastapi import Depends, Path, Request

from .auth_routes import current_customer
from .favourite_schemas import (
    ITEM_PATTERN,
    FavouriteList,
    FavouriteState,
    SaveFavourite,
)

Customer = Annotated[dict, Depends(current_customer)]


async def list_favourites(request: Request, customer: Customer) -> FavouriteList:
    """Return this customer's saved restaurants and dishes across all cities."""
    return await request.app.state.favourites.list_saved(customer)


async def save_favourite(
    body: SaveFavourite, request: Request, customer: Customer
) -> FavouriteState:
    return await request.app.state.favourites.save(customer, body.item_id)


async def remove_favourite(
    favourite_id: Annotated[str, Path(pattern=ITEM_PATTERN)],
    request: Request,
    customer: Customer,
) -> FavouriteState:
    return await request.app.state.favourites.remove(customer, favourite_id)
