from datetime import UTC
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .schemas import Login, RegisteredUser, Registration, TokenResponse
from .services.auth import AuthService, Unauthorized, public_user

COOKIE = "twiggy_refresh"
PATH = "/api/auth"
bearer = HTTPBearer(auto_error=False)


def auth(request: Request) -> AuthService:
    return request.app.state.auth


def verify_browser(request: Request):
    origin = request.headers.get("origin")
    if request.headers.get("x-twiggy") != "web" or (
        origin and origin not in request.app.state.origins
    ):
        raise HTTPException(403, "Untrusted request")


def set_session(response: Response, service: AuthService, result):
    body, refresh, expiry = result
    response.set_cookie(
        COOKIE,
        refresh,
        httponly=True,
        samesite="strict",
        path=PATH,
        secure=service.settings.environment == "production",
        expires=expiry.astimezone(UTC),
    )
    return body


async def register(body: Registration, request: Request) -> RegisteredUser:
    return await request.app.state.registration.register(body)


async def login(
    body: Login, response: Response, service: Annotated[AuthService, Depends(auth)]
) -> TokenResponse:
    return set_session(response, service, await service.login(body))


async def refresh(
    request: Request, response: Response, service: Annotated[AuthService, Depends(auth)]
) -> TokenResponse:
    return set_session(
        response, service, await service.refresh(request.cookies.get(COOKIE, ""))
    )


async def logout(request: Request, service: Annotated[AuthService, Depends(auth)]):
    await service.logout(request.cookies.get(COOKIE, ""))
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE,
        path=PATH,
        httponly=True,
        samesite="strict",
        secure=service.settings.environment == "production",
    )
    return response


async def current_customer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    service: Annotated[AuthService, Depends(auth)],
) -> dict:
    if not credentials:
        raise Unauthorized
    return await service.verified_customer(credentials.credentials)


async def current_user(
    customer: Annotated[dict, Depends(current_customer)],
) -> RegisteredUser:
    return public_user(customer)


async def me(user: Annotated[RegisteredUser, Depends(current_user)]) -> RegisteredUser:
    return user
