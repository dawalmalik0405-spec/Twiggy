from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

from bson import ObjectId

from ..eval_schemas import EvaluationProfile, EvaluationToken
from .auth import AuthService
from .delivery import CENTRES


class EvaluationService:
    def __init__(self, auth: AuthService):
        self.auth = auth

    async def create(self, profile: EvaluationProfile) -> EvaluationToken:
        now = datetime.now(UTC)
        lat, lng = CENTRES[profile.city]
        address = {
            "id": uuid4().hex,
            "label": "Evaluation",
            "city": profile.city,
            "house": "1",
            "line": "Simulated delivery point",
            "locality": "City centre",
            "postal": {
                "Bengaluru": "560001",
                "Delhi": "110001",
                "Mumbai": "400001",
                "Pune": "411001",
                "Chennai": "600001",
                "Hyderabad": "500001",
            }[profile.city],
            "lat": lat,
            "lng": lng,
        }
        user = {
            "_id": ObjectId(),
            "account_type": "customer",
            "is_evaluation": True,
            "name": "Evaluation user",
            "email": f"eval-{uuid4().hex}@example.com",
            "phone": None,
            "preferred_city": profile.city,
            "diet": profile.diet,
            "allergens": profile.allergens,
            "budget": profile.budget,
            "addresses": [address],
            "default_address_id": address["id"],
            "preferences_complete": True,
            "allergens_confirmed": True,
            "created_at": now,
            "updated_at": now,
        }
        await self.auth.users.insert(user)
        expiry = now + timedelta(minutes=self.auth.settings.access_token_expire_minutes)
        session = await self.auth.sessions.create(
            user["_id"], token_urlsafe(48), expiry
        )
        return EvaluationToken(token=self.auth.issue(user, session).access_token)
