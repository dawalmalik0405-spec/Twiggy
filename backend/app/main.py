from collections import defaultdict, deque
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from starlette.routing import Route

from mcp_server.auth import BearerAuth
from mcp_server.mcp_tool import register_tools
from mcp_server.oauth_routes import install_oauth
from mcp_server.server import create_mcp

from . import (
    address_routes,
    auth_routes,
    cart_routes,
    eval_routes,
    favourite_routes,
    genie_routes,
    health_routes,
    order_routes,
    profile_routes,
    restaurant_routes,
)
from .cart_schemas import CartWarning
from .config import ROOT, WebSettings
from .database import connect
from .order_schemas import Preview
from .repositories.carts import Carts
from .repositories.favourites import Favourites
from .repositories.orders import Orders
from .repositories.restaurants import Restaurants
from .repositories.sessions import Sessions
from .repositories.users import EmailTaken, Users
from .schemas import ApiError
from .services.addresses import AddressConflict, AddressMissing, AddressService
from .services.auth import AuthService, Unauthorized
from .services.cart import CartError, CartService
from .services.evaluation import EvaluationService
from .services.favourites import FavouriteService
from .services.orders import OrderService
from .services.profile import ProfileService
from .services.registration import RegistrationService
from .services.restaurants import DishMissing, RestaurantMissing, RestaurantService
from .website import install_website


def error(status: int, code: str, message: str):
    return JSONResponse(
        status_code=status, content=ApiError(code=code, message=message).model_dump()
    )


def create_app(settings: WebSettings) -> FastAPI:

    mcp = create_mcp(settings.oauth_origin)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with connect(settings) as db:
            app.state.db = db
            app.state.genie = genie_routes.ChatRuntime()
            users = Users(db)
            await users.ensure_indexes()
            app.state.registration = RegistrationService(users)
            app.state.profiles = ProfileService(users)
            app.state.addresses = AddressService(users)
            catalogue = Restaurants(db)
            favourites = Favourites(db)
            await favourites.ensure_indexes()
            app.state.favourites = FavouriteService(
                favourites, catalogue, settings.travel_kmph
            )
            app.state.restaurants = RestaurantService(catalogue, settings.travel_kmph)
            carts = Carts(db)
            await carts.ensure_indexes()
            app.state.carts = CartService(carts, catalogue, settings)
            orders = Orders(db)
            await orders.ensure_indexes()
            app.state.orders = OrderService(
                orders, app.state.carts, settings.order_simulation_speed
            )
            sessions = Sessions(db)
            await sessions.ensure_indexes()
            app.state.auth = AuthService(users, sessions, settings)
            await app.state.oauth.start(db, app.state.auth)
            app.state.evaluation = EvaluationService(app.state.auth)

            async with mcp.session_manager.run():
                yield

    app = FastAPI(title="Twiggy", lifespan=lifespan)
    install_oauth(app, settings)
    app.state.mcp = mcp
    register_tools(mcp, app.state)
    app.state.origins = settings.allowed_origins

    # Per-worker limit. Trust the ASGI peer address, never raw forwarding headers.
    attempts: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def protect_credentials(request: Request, call_next):
        if (request.method == "GET" and request.url.path == "/authorize") or (
            request.method == "POST"
            and request.url.path
            in {
                "/authorize",
                "/token",
                "/revoke",
                "/api/auth/register",
                "/api/auth/login",
                "/api/eval/token",
                "/oauth/consent",
                "/register",
            }
        ):
            now = monotonic()
            for key in list(attempts):
                if attempts[key][-1] <= now - 60:
                    del attempts[key]
            recent = attempts[
                (request.url.path, request.client.host if request.client else "unknown")
            ]
            while recent and recent[0] <= now - 60:
                recent.popleft()
            limit = (
                120
                if request.url.path
                in {"/api/eval/token", "/authorize", "/token", "/revoke"}
                else 10
            )
            if len(recent) >= limit:
                return error(
                    429, "RATE_LIMITED", "Please wait a minute before trying again."
                )
            recent.append(now)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["POST", "GET", "PATCH", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Twiggy"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # FastAPI's default error payload can echo a rejected password.
        if request.url.path != "/api/auth/register":
            return error(422, "INVALID_INPUT", "Check the supplied fields.")
        return error(
            422, "INVALID_REGISTRATION", "Check your name, email, password and city."
        )

    @app.exception_handler(CartError)
    async def cart_error(request: Request, exc: CartError):
        return JSONResponse(
            status_code=exc.status, content=exc.warning.model_dump(exclude_none=True)
        )

    @app.exception_handler(RestaurantMissing)
    async def restaurant_missing(request: Request, exc: RestaurantMissing):
        return error(404, "RESTAURANT_NOT_FOUND", "Restaurant not found.")

    @app.exception_handler(DishMissing)
    async def dish_missing(request: Request, exc: DishMissing):
        return error(404, "DISH_NOT_FOUND", "Dish not found.")

    @app.exception_handler(AddressMissing)
    async def address_missing(request: Request, exc: AddressMissing):
        return error(404, "ADDRESS_NOT_FOUND", "Address not found.")

    @app.exception_handler(AddressConflict)
    async def address_conflict(request: Request, exc: AddressConflict):
        return error(
            409, "ADDRESS_CONFLICT", "Addresses changed. Refresh and try again."
        )

    @app.exception_handler(EmailTaken)
    async def duplicate(request: Request, exc: EmailTaken):
        return error(409, "EMAIL_TAKEN", "That email is already registered.")

    @app.exception_handler(Unauthorized)
    async def unauthorized(request: Request, exc: Unauthorized):
        if request.url.path == "/api/auth/login":
            return error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
        return error(401, "SESSION_EXPIRED", "Please sign in again.")

    @app.exception_handler(PyMongoError)
    async def unavailable(request: Request, exc: PyMongoError):
        return error(
            503,
            "DATABASE_UNAVAILABLE",
            "Service temporarily unavailable. Try again later.",
        )

    # Authentication
    browser = [Depends(auth_routes.verify_browser)]
    auth_tags = ["Authentication"]
    app.post(
        "/api/auth/register",
        tags=auth_tags,
        status_code=201,
        responses={code: {"model": ApiError} for code in (409, 422, 429, 503)},
    )(auth_routes.register)
    app.post("/api/auth/login", tags=auth_tags, dependencies=browser)(auth_routes.login)
    app.post("/api/auth/refresh", tags=auth_tags, dependencies=browser)(
        auth_routes.refresh
    )
    app.post("/api/auth/logout", tags=auth_tags, dependencies=browser, status_code=204)(
        auth_routes.logout
    )
    app.get("/api/auth/me", tags=auth_tags)(auth_routes.me)

    read_errors = {code: {"model": ApiError} for code in (401, 503)}
    input_errors = {**read_errors, 422: {"model": ApiError}}
    write_errors = {**input_errors, 409: {"model": ApiError}}

    # Profile
    app.get("/api/profile", tags=["Profile"], responses=read_errors)(
        profile_routes.get_profile
    )
    app.patch("/api/profile", tags=["Profile"], responses=write_errors)(
        profile_routes.update_profile
    )
    app.patch("/api/profile/preferences", tags=["Profile"], responses=input_errors)(
        profile_routes.update_preferences
    )

    # Delivery addresses
    item_errors = {**write_errors, 404: {"model": ApiError}}
    app.get("/api/addresses", tags=["Addresses"], responses=read_errors)(
        address_routes.list_addresses
    )
    app.post(
        "/api/addresses", tags=["Addresses"], status_code=201, responses=write_errors
    )(address_routes.create_address)
    app.patch("/api/addresses/{address_id}", tags=["Addresses"], responses=item_errors)(
        address_routes.update_address
    )
    app.delete(
        "/api/addresses/{address_id}", tags=["Addresses"], responses=item_errors
    )(address_routes.delete_address)
    app.put(
        "/api/addresses/{address_id}/default", tags=["Addresses"], responses=item_errors
    )(address_routes.set_default_address)

    # Restaurants
    detail_errors = {**input_errors, 404: {"model": ApiError}}
    app.get("/api/cities", tags=["Restaurants"], responses=read_errors)(
        restaurant_routes.list_cities
    )
    app.get("/api/restaurants", tags=["Restaurants"], responses=input_errors)(
        restaurant_routes.list_restaurants
    )

    app.get(
        "/api/restaurants/{restaurant_id}",
        tags=["Restaurants"],
        responses=detail_errors,
    )(restaurant_routes.restaurant_details)
    app.get(
        "/api/restaurants/{restaurant_id}/menu",
        tags=["Restaurants"],
        responses=detail_errors,
    )(restaurant_routes.restaurant_menu)

    # Food discovery
    app.get("/api/search", tags=["Discovery"], responses=input_errors)(
        restaurant_routes.search
    )
    app.get("/api/dishes", tags=["Discovery"], responses=input_errors)(
        restaurant_routes.list_dishes
    )
    app.get("/api/dishes/{dish_id}", tags=["Discovery"], responses=detail_errors)(
        restaurant_routes.dish_details
    )

    # Cart
    cart_errors = {**detail_errors, 409: {"model": CartWarning}}
    app.get("/api/cart", tags=["Cart"], responses=detail_errors)(cart_routes.view)
    app.post("/api/cart/items", tags=["Cart"], responses=cart_errors)(cart_routes.add)
    app.patch("/api/cart/items/{dish_id}", tags=["Cart"], responses=cart_errors)(
        cart_routes.update
    )
    app.delete("/api/cart/items/{dish_id}", tags=["Cart"], responses=cart_errors)(
        cart_routes.remove
    )
    app.delete("/api/cart", tags=["Cart"], responses=cart_errors)(cart_routes.clear)

    # Orders and simulated checkout
    app.post("/api/orders/preview", tags=["Orders"], responses=cart_errors)(
        order_routes.preview
    )
    app.post(
        "/api/orders",
        tags=["Orders"],
        status_code=201,
        responses={
            **cart_errors,
            202: {"model": Preview, "description": "Second approval required"},
        },
    )(order_routes.place)
    app.get("/api/orders", tags=["Orders"], responses=input_errors)(
        order_routes.history
    )
    app.get("/api/orders/{order_id}", tags=["Orders"], responses=detail_errors)(
        order_routes.details
    )
    app.get("/api/orders/{order_id}/track", tags=["Orders"], responses=detail_errors)(
        order_routes.track
    )
    app.post("/api/orders/{order_id}/cancel", tags=["Orders"], responses=cart_errors)(
        order_routes.cancel
    )
    app.post("/api/orders/{order_id}/reorder", tags=["Orders"], responses=cart_errors)(
        order_routes.reorder
    )

    # Genie
    app.post("/api/genie/chat", tags=["Genie"])(genie_routes.chat)
    app.get("/api/genie/conversations", tags=["Genie"])(genie_routes.conversations)
    app.get("/api/genie/conversations/{chat_id}", tags=["Genie"])(genie_routes.history)
    app.delete("/api/genie/conversations/{chat_id}", tags=["Genie"])(
        genie_routes.delete
    )
    app.get("/api/genie/orders/{order_id}/events", tags=["Genie"])(
        genie_routes.order_events
    )

    # Favourites
    app.get("/api/favourites", tags=["Favourites"], responses=read_errors)(
        favourite_routes.list_favourites
    )
    app.post("/api/favourites", tags=["Favourites"], responses=detail_errors)(
        favourite_routes.save_favourite
    )
    app.delete(
        "/api/favourites/{favourite_id}", tags=["Favourites"], responses=input_errors
    )(favourite_routes.remove_favourite)

    # Evaluation and operational health
    if settings.enable_eval:
        app.post(
            "/api/eval/token",
            tags=["Evaluation"],
            responses={code: {"model": ApiError} for code in (422, 429, 503)},
        )(eval_routes.issue_token)
    app.get("/api/health", tags=["Health"])(health_routes.health)
    app.get(
        "/api/health/ready",
        tags=["Health"],
        responses={503: {"description": "MongoDB unavailable"}},
    )(health_routes.ready)

    # Keep the original path for FastMCP. Only this endpoint uses MCP auth.
    app.router.routes.append(Route("/mcp", endpoint=BearerAuth(mcp_app)))
    install_website(app, ROOT / "frontend" / "dist")

    return app


app = create_app(WebSettings())
