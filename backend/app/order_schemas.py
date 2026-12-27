from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .cart_schemas import CartLine


class CheckoutInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PreviewInput(CheckoutInput):
    address_id: str | None = Field(None, min_length=1, max_length=128)
    version: int | None = Field(None, strict=True, ge=0)


class PlaceInput(CheckoutInput):
    confirmation_id: str = Field(min_length=1, max_length=128)


class ReorderInput(CheckoutInput):
    approval_token: str | None = Field(None, min_length=1, max_length=4096)


class Summary(BaseModel):
    restaurant_id: str
    restaurant: str
    address: str
    items: list[CartLine]
    subtotal: int
    total: int
    eta_minutes: int
    warnings: list[str]


class Preview(Summary):
    confirmation_id: str
    expires_at: datetime
    requires_second: bool
    stage: Literal["review", "second"]


Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]


class Event(BaseModel):
    status: Status
    at: datetime


class Order(Summary):
    id: str
    created_at: datetime
    status: Status
    history: list[Event]
    can_cancel: bool


class OrderPage(BaseModel):
    orders: list[Order]
    page: int
    page_size: int
    has_more: bool
