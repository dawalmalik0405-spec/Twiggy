import asyncio
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError


async def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


async def ready(request: Request) -> dict[str, Literal["ready"]]:
    try:
        async with asyncio.timeout(3):
            await request.app.state.db.command("ping")
    except (PyMongoError, TimeoutError):
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ready"}
