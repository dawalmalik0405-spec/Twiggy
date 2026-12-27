"""Serve the Vite build beside the API without intercepting protocol paths."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route


def install_website(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.is_file():
        return  # Backend-only development uses the Vite server.

    async def page(request):
        return FileResponse(index)

    @app.exception_handler(404)
    async def missing(request, exc):
        path = request.url.path.strip("/")
        reserved = {
            "api",
            "mcp",
            "oauth",
            "authorize",
            "token",
            "revoke",
            "register",
            "assets",
            "docs",
            "redoc",
            ".well-known",
        }
        if (
            request.method in {"GET", "HEAD"}
            and "text/html" in request.headers.get("accept", "")
            and path.split("/", 1)[0] not in reserved
            and "." not in path
        ):
            return FileResponse(index, status_code=404)
        return await http_exception_handler(request, exc)

    # Only browser GET/HEAD requests match. POST /register belongs to OAuth.
    for path in (
        "/",
        "/login",
        "/register",
        "/genie",
        "/profile",
        "/preferences",
        "/onboarding",
        "/addresses",
        "/cart",
        "/checkout",
        "/orders",
        "/orders/{order_id}",
        "/orders/{order_id}/success",
    ):
        app.router.routes.append(Route(path, page, methods=["GET"]))

    # Keep API redirects and errors intact instead of mounting a catch-all.
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    images = StaticFiles(directory=dist)

    async def photo(request):
        return await images.get_response(
            request.path_params["name"] + ".webp", request.scope
        )

    app.router.routes.append(Route("/{name}.webp", photo, methods=["GET"]))
