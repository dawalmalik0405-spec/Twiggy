from typing import Annotated

from fastapi import Depends, Request

from .auth_routes import current_customer
from .schemas import AddressBook, AddressCreate, AddressUpdate

Customer = Annotated[dict, Depends(current_customer)]


async def list_addresses(customer: Customer) -> AddressBook:
    """Read only the verified customer's embedded addresses and default selection."""
    return AddressBook.model_validate(customer)


async def create_address(
    body: AddressCreate, request: Request, customer: Customer
) -> AddressBook:
    return await request.app.state.addresses.create(customer, body)


async def update_address(
    address_id: str, body: AddressUpdate, request: Request, customer: Customer
) -> AddressBook:
    return await request.app.state.addresses.update(customer, address_id, body)


async def delete_address(
    address_id: str, request: Request, customer: Customer
) -> AddressBook:
    return await request.app.state.addresses.delete(customer, address_id)


async def set_default_address(
    address_id: str, request: Request, customer: Customer
) -> AddressBook:
    return await request.app.state.addresses.set_default(customer, address_id)
