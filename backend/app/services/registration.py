from datetime import UTC, datetime

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher

from ..repositories.users import Users
from ..schemas import RegisteredUser, Registration


class RegistrationService:
    def __init__(self, users: Users):
        self.users = users
        self.hasher = PasswordHasher()
        # Limit simultaneous memory-intensive hashes without blocking the event loop.
        self.hash_slots = CapacityLimiter(2)

    async def register(self, request: Registration) -> RegisteredUser:
        email = request.email.lower()
        password_hash = await to_thread.run_sync(
            self.hasher.hash,
            request.password.get_secret_value(),
            limiter=self.hash_slots,
        )
        now = datetime.now(UTC)
        user_id = await self.users.insert(
            {
                "email": email,
                "name": request.name,
                "password_hash": password_hash,
                "preferred_city": request.city,
                "account_type": "customer",
                "phone": None,
                "addresses": [],
                "default_address_id": None,
                "diet": None,
                "allergens": [],
                "budget": 500,
                "preferences_complete": False,
                "created_at": now,
                "updated_at": now,
            }
        )
        return RegisteredUser(
            id=user_id, email=email, name=request.name, city=request.city
        )
