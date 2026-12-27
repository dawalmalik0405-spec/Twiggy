from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .restaurant_schemas import DishResult, RestaurantInfo

ITEM_PATTERN = r"^(R[0-9]{3}|D[0-9]{4})$"
ItemId = Annotated[str, Field(pattern=ITEM_PATTERN)]


class SaveFavourite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: ItemId


class FavouriteState(BaseModel):
    favourite_id: ItemId
    saved: bool


class FavouriteList(BaseModel):
    restaurants: list[RestaurantInfo]
    dishes: list[DishResult]
    unavailable_ids: list[str]
