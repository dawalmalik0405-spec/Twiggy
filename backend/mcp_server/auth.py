"""Authenticate the stateless MCP transport before the SDK reads the request."""

from contextvars import ContextVar

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.services.auth import Unauthorized

_customer: ContextVar[dict | None] = ContextVar("twiggy_mcp_customer", default=None)


def current_customer() -> dict:
    """Used by tool handlers. The model never supplies a customer ID."""
    customer = _customer.get()
    if customer is None:
        raise Unauthorized
    return customer


class BearerAuth:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # This wrapper runs before the mounted SDK replaces the parent app in scope.
        headers = Headers(scope=scope).getlist("authorization")
        parts = headers[0].split() if len(headers) == 1 else []
        try:
            if (
                len(parts) != 2
                or parts[0].lower() != "bearer"
                or not parts[1].isascii()
            ):
                raise Unauthorized
            state = scope["app"].state
            if parts[1].startswith("tw_mcp_"):
                customer = await state.oauth.customer(parts[1])
            else:
                customer = await state.auth.verified_customer(parts[1])
        except Unauthorized:
            response = JSONResponse(
                {
                    "code": "UNAUTHORIZED",
                    "message": "A valid bearer token is required.",
                },
                status_code=401,
                headers={
                    "WWW-Authenticate": f'Bearer realm="twiggy", resource_metadata="{scope["app"].state.oauth.origin}/.well-known/oauth-protected-resource/mcp", scope="twiggy"'
                },
            )
            await response(scope, receive, send)
            return

        binding = _customer.set(customer)
        try:
            await self.app(scope, receive, send)
        finally:
            _customer.reset(binding)
