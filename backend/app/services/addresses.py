from uuid import uuid4

from ..repositories.users import Users
from ..schemas import AddressBook, AddressCreate, AddressUpdate


class AddressMissing(Exception):
    pass


class AddressConflict(Exception):
    pass


def owned_address(customer: dict, address_id: str) -> dict:
    for address in customer["addresses"]:
        if address["id"] == address_id:
            return address
    raise AddressMissing


class AddressService:
    def __init__(self, users: Users):
        self.users = users

    async def _save(
        self, customer: dict, entries: list[dict], default_id: str | None
    ) -> AddressBook:
        if not any(entry["id"] == default_id for entry in entries):
            default_id = entries[0]["id"] if entries else None
        saved = await self.users.save_addresses(customer, entries, default_id)
        if saved is None:
            raise AddressConflict
        return AddressBook.model_validate(saved)

    async def create(self, customer: dict, body: AddressCreate) -> AddressBook:
        entry = {"id": uuid4().hex, **body.model_dump(exclude={"make_default"})}
        default = entry["id"] if body.make_default else customer["default_address_id"]
        return await self._save(customer, [*customer["addresses"], entry], default)

    async def update(
        self, customer: dict, address_id: str, body: AddressUpdate
    ) -> AddressBook:
        original = owned_address(customer, address_id)
        changes = body.model_dump(exclude_unset=True, exclude={"make_default"})
        updated = {**original, **changes}
        if updated["city"] != original["city"] and "lat" not in changes:
            updated.update(lat=None, lng=None)
        entries = [
            updated if entry["id"] == address_id else entry
            for entry in customer["addresses"]
        ]
        default = address_id if body.make_default else customer["default_address_id"]
        return await self._save(customer, entries, default)

    async def delete(self, customer: dict, address_id: str) -> AddressBook:
        owned_address(customer, address_id)
        entries = [a for a in customer["addresses"] if a["id"] != address_id]
        return await self._save(customer, entries, customer["default_address_id"])

    async def set_default(self, customer: dict, address_id: str) -> AddressBook:
        owned_address(customer, address_id)
        return await self._save(customer, customer["addresses"], address_id)
