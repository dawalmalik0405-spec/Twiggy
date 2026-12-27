from typing import Annotated

from fastapi import Depends, Request

from .auth_routes import current_customer
from .schemas import PreferenceUpdate, Profile, ProfileUpdate
from .services.profile import customer_profile


async def get_profile(customer: Annotated[dict, Depends(current_customer)]) -> Profile:
    """Return the profile belonging to the verified bearer session."""
    return customer_profile(customer)


async def update_profile(
    body: ProfileUpdate,
    request: Request,
    customer: Annotated[dict, Depends(current_customer)],
) -> Profile:
    return await request.app.state.profiles.update(customer, body)


async def update_preferences(
    body: PreferenceUpdate,
    request: Request,
    customer: Annotated[dict, Depends(current_customer)],
) -> Profile:
    return await request.app.state.profiles.update(customer, body)
