from ..repositories.users import Users
from ..schemas import PreferenceUpdate, Profile, ProfileUpdate
from .auth import Unauthorized


def customer_profile(customer: dict) -> Profile:
    """Map only approved fields from the authenticated customer's document."""
    return Profile(
        id=str(customer["_id"]),
        name=customer["name"],
        email=customer["email"],
        city=customer["preferred_city"],
        phone=customer["phone"],
        diet=customer["diet"],
        allergens=customer["allergens"],
        budget=customer["budget"],
        preferences_complete=customer["preferences_complete"],
        addresses=customer["addresses"],
        default_address_id=customer["default_address_id"],
        account_type=customer["account_type"],
        created_at=customer["created_at"],
        updated_at=customer["updated_at"],
    )


class ProfileService:
    def __init__(self, users: Users):
        self.users = users

    async def update(
        self, customer: dict, body: ProfileUpdate | PreferenceUpdate
    ) -> Profile:
        changes = body.model_dump(exclude_unset=True)
        if "email" in changes:
            changes["email"] = changes["email"].lower()
        if "city" in changes:
            changes["preferred_city"] = changes.pop("city")
        if "allergens" in changes:
            changes["allergens_confirmed"] = True
        updated = await self.users.update_profile(customer["_id"], changes)
        if not updated:
            raise Unauthorized
        return customer_profile(updated)
