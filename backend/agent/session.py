"""Terminal sign-in. Credentials and cookies stay outside model messages."""

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx

from app.schemas import TokenResponse


def backend_base(backend_url: str | None = None) -> str:
    if backend_url is None:
        from app.config import Settings

        backend_url = Settings().backend_url
    url = httpx.URL(backend_url.rstrip("/"))
    if url.userinfo or url.query or url.fragment or not url.host:
        raise ValueError("Expected a backend base URL without credentials or query.")
    if url.scheme != "https" and not (
        url.scheme == "http" and url.host in {"127.0.0.1", "localhost", "::1"}
    ):
        raise ValueError("Remote Twiggy connections require HTTPS.")
    return str(url).rstrip("/")


class CustomerSession(httpx.Auth):
    """Use a private HTTP cookie jar for refresh and logout, separate from MCP."""

    def __init__(self, backend_url: str | None = None):
        self.base_url = backend_base(backend_url)
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-Twiggy": "web"},
            timeout=20,
            follow_redirects=False,
        )
        self._lock = asyncio.Lock()
        self._login: TokenResponse | None = None

    async def __aenter__(self):
        await self._http.__aenter__()
        return self

    @property
    def user_id(self) -> str:
        if self._login is None:
            raise RuntimeError("Sign in to Twiggy first.")
        return self._login.user.id

    async def __aexit__(self, *exc):
        try:
            if self._login is not None:
                try:
                    response = await self._http.post("/api/auth/logout")
                    response.raise_for_status()
                except httpx.HTTPError:
                    print(
                        "Could not confirm sign-out with Twiggy. Local credentials cleared."
                    )
        finally:
            self._login = None
            self._http.cookies.clear()
            await self._http.aclose()

    async def login(self, email: str, password: str) -> None:
        if self._login is not None:
            raise RuntimeError("Start a new session to switch accounts.")
        response = await self._http.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        response.raise_for_status()
        self._login = TokenResponse.model_validate(response.json())

    async def async_auth_flow(
        self, request: httpx.Request
    ) -> AsyncGenerator[httpx.Request, httpx.Response]:
        if request.url != httpx.URL(self.base_url + "/mcp"):
            raise ValueError(
                "Only send Twiggy credentials to the configured MCP endpoint."
            )
        async with self._lock:
            if self._login is None:
                raise RuntimeError("Sign in to Twiggy first.")
            # Refresh before dispatch so a future write is never replayed on a 401.
            if self._login.expires_at <= datetime.now(UTC) + timedelta(seconds=30):
                response = await self._http.post("/api/auth/refresh")
                response.raise_for_status()
                renewed = TokenResponse.model_validate(response.json())
                if renewed.user.id != self._login.user.id:
                    raise RuntimeError("Account changed. Please sign in again.")
                self._login = renewed
            request.headers["Authorization"] = f"Bearer {self._login.access_token}"
        yield request
