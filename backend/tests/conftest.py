import asyncio
from contextlib import asynccontextmanager

import pytest


@pytest.fixture(scope="module")
def app_lifespan():
    """Keep AnyIO startup and teardown in one task across pytest fixture yields."""

    @asynccontextmanager
    async def run(app):
        started = asyncio.Event()
        stop = asyncio.Event()

        async def serve():
            try:
                async with app.router.lifespan_context(app):
                    started.set()
                    await stop.wait()
            finally:
                started.set()  # Also wake the caller on startup failure.

        task = asyncio.create_task(serve())
        try:
            await started.wait()
            if task.done():
                task.result()
            yield
        finally:
            stop.set()
            await task

    return run
