from typing import Annotated, Literal

from fastapi import Depends, Query, Request, Response

from .auth_routes import current_customer
from .cart_schemas import CartView
from .order_schemas import (
    Order,
    OrderPage,
    PlaceInput,
    Preview,
    PreviewInput,
    ReorderInput,
)

Customer = Annotated[dict, Depends(current_customer)]


async def preview(
    request: Request, customer: Customer, body: PreviewInput | None = None
) -> Preview:
    return await request.app.state.orders.preview(customer, body or PreviewInput())


async def place(
    request: Request, response: Response, customer: Customer, body: PlaceInput
) -> Order | Preview:
    result = await request.app.state.orders.place(customer, body.confirmation_id)
    if isinstance(result, Preview):
        response.status_code = 202
    return result


async def history(
    request: Request,
    customer: Customer,
    section: Literal["all", "active", "cancelled", "delivered"] = "all",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> OrderPage:
    return await request.app.state.orders.history(customer, page, page_size, section)


async def details(request: Request, customer: Customer, order_id: str) -> Order:
    return await request.app.state.orders.get(customer, order_id)


async def track(request: Request, customer: Customer, order_id: str) -> Order:
    return await request.app.state.orders.get(customer, order_id)


async def cancel(request: Request, customer: Customer, order_id: str) -> Order:
    return await request.app.state.orders.get(customer, order_id, cancel=True)


async def reorder(
    request: Request,
    customer: Customer,
    order_id: str,
    body: ReorderInput | None = None,
) -> CartView:
    return await request.app.state.orders.reorder(
        customer, order_id, body.approval_token if body else None
    )
