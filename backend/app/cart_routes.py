from typing import Annotated

from fastapi import Depends, Query, Request

from .auth_routes import current_customer
from .cart_schemas import AddItem, CartChange, CartView

Customer = Annotated[dict, Depends(current_customer)]
Version = Annotated[int | None, Query(ge=0)]


async def view(request: Request, customer: Customer) -> CartView:
    return await request.app.state.carts.view(customer)


async def add(body: AddItem, request: Request, customer: Customer) -> CartView:
    return await request.app.state.carts.change(customer, body.dish_id, body, add=True)


async def update(
    dish_id: str, body: CartChange, request: Request, customer: Customer
) -> CartView:
    return await request.app.state.carts.change(customer, dish_id, body, add=False)


async def remove(
    dish_id: str, request: Request, customer: Customer, version: Version = None
) -> CartView:
    return await request.app.state.carts.remove(customer, version, dish_id)


async def clear(
    request: Request, customer: Customer, version: Version = None
) -> CartView:
    return await request.app.state.carts.remove(customer, version)
