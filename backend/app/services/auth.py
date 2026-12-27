from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from bson import ObjectId
from bson.errors import InvalidId

from ..config import WebSettings
from ..repositories.sessions import Sessions
from ..repositories.users import Users
from ..schemas import Login, RegisteredUser, TokenResponse


class Unauthorized(Exception):
    pass


def public_user(user: dict) -> RegisteredUser:
    return RegisteredUser(
        id=str(user["_id"]),
        name=user["name"],
        email=user["email"],
        city=user["preferred_city"],
    )


class AuthService:
    def __init__(self, users: Users, sessions: Sessions, settings: WebSettings):
        self.users = users
        self.sessions = sessions
        self.settings = settings
        self.hasher = PasswordHasher()
        self.hash_slots = CapacityLimiter(2)
        # Perform the same password check even for an unknown email.
        self.fallback_hash = self.hasher.hash(token_urlsafe(32))

    def issue(self, user, session):
        now = datetime.now(UTC)
        expiry = min(
            now + timedelta(minutes=self.settings.access_token_expire_minutes),
            session["expires_at"],
        )
        token = jwt.encode(
            {
                "sub": str(user["_id"]),
                "sid": str(session["_id"]),
                "iat": now,
                "exp": expiry,
                "iss": "twiggy",
                "aud": "twiggy-api",
            },
            self.settings.jwt_secret.get_secret_value(),
            algorithm=self.settings.jwt_algorithm,
        )
        return TokenResponse(
            access_token=token, expires_at=expiry, user=public_user(user)
        )

    async def authenticate(self, body: Login) -> dict:
        user = await self.users.by_email(body.email.lower())
        stored = user["password_hash"] if user else self.fallback_hash
        try:
            await to_thread.run_sync(
                self.hasher.verify,
                stored,
                body.password.get_secret_value(),
                limiter=self.hash_slots,
            )
        except VerifyMismatchError:
            raise Unauthorized from None
        if not user:
            raise Unauthorized
        return user

    async def login(self, body: Login):
        user = await self.authenticate(body)
        refresh = token_urlsafe(48)
        expiry = datetime.now(UTC) + timedelta(
            days=self.settings.refresh_token_expire_days
        )
        session = await self.sessions.create(user["_id"], refresh, expiry)
        return self.issue(user, session), refresh, expiry

    async def refresh(self, old: str):
        if not old:
            raise Unauthorized
        token = token_urlsafe(48)
        session = await self.sessions.rotate(old, token)
        if not session:
            raise Unauthorized
        user = await self.users.by_id(session["user_id"])
        if not user:
            await self.sessions.revoke(token)
            raise Unauthorized
        return self.issue(user, session), token, session["expires_at"]

    async def verified_customer(self, token: str) -> dict:
        try:
            claims = jwt.decode(
                token,
                self.settings.jwt_secret.get_secret_value(),
                algorithms=[self.settings.jwt_algorithm],
                issuer="twiggy",
                audience="twiggy-api",
                options={"require": ["exp", "iat", "sub", "sid"]},
            )
            uid = ObjectId(claims["sub"])
            sid = ObjectId(claims["sid"])
        except (jwt.InvalidTokenError, InvalidId, TypeError):
            raise Unauthorized from None
        if not await self.sessions.active(sid, uid):
            raise Unauthorized
        user = await self.users.by_id(uid)
        if not user:
            raise Unauthorized
        return user

    async def logout(self, refresh: str):
        if refresh:
            await self.sessions.revoke(refresh)
