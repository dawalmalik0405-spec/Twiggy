from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .restaurant_schemas import RestaurantInfo
from .schemas import ApiError

Quantity = Annotated[int, Field(strict=True, ge=1, le=20)]


class CartChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: Quantity
    version: int | None = Field(None, strict=True, ge=0)
    approval_token: str | None = Field(None, min_length=1, max_length=4096)
    max_total: int | None = Field(None, strict=True, ge=0)


class AddItem(CartChange):
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: Quantity = 1


class CartLine(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant_name: str | None = None
    quantity: Quantity
    price: int
    line_total: int
    prep_minutes: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    rating: float
    allergens: list[str]
    blocked_reason: str | None


class CartView(BaseModel):
    version: int
    restaurant: RestaurantInfo | None = None
    items: list[CartLine] = Field(default_factory=list)
    subtotal: int = 0
    total: int = 0
    budget: int
    remaining: int
    eta_minutes: int | None = None
    location_source: str | None = None
    warnings: list[str] = Field(default_factory=list)
    requires_second_confirmation: bool = False


class CartWarning(ApiError):
    approval_token: str | None = None
    proposed_total: int | None = None
    budget: int | None = None
    replaces_cart: bool = False
