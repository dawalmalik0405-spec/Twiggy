"""Run from backend with .venv/Scripts/python.exe tests/browser_registration.py."""

import asyncio
import os
import shutil
import socket
import sys
from pathlib import Path
from uuid import uuid4

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import ROOT, WebSettings
from app.database import connect
from app.main import create_app
from app.seed import SOURCE, load_catalogue


async def main():
    name = "twiggy_browser_" + uuid4().hex[:22]
    settings = WebSettings(
        mongodb_database=name,
        allowed_origins=["http://127.0.0.1:5189"],
        order_simulation_speed=3,
    )
    async with connect(settings) as db, asyncio.TaskGroup() as tasks:
        assert db.name == name
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            settings.environment = "test"
            settings.oauth_origin = f"http://127.0.0.1:{port}"
            settings.oauth_redirect_uris = ["http://127.0.0.1:5189/oauth/callback"]
            server = uvicorn.Server(
                uvicorn.Config(create_app(settings), log_level="warning")
            )
            task = tasks.create_task(server.serve(sockets=[sock]))
            try:
                restaurants, dishes = load_catalogue(SOURCE)
                await db.restaurants.insert_many(list(restaurants.values()))
                await db.dishes.insert_many(list(dishes.values()))
                async with asyncio.timeout(30):
                    while not server.started:
                        if task.done():
                            raise RuntimeError("API failed to start")
                        await asyncio.sleep(0.1)
                process = await asyncio.create_subprocess_exec(
                    shutil.which("node"),
                    "node_modules/@playwright/test/cli.js",
                    "test",
                    "--config",
                    "registration.config.ts",
                    cwd=ROOT / "frontend",
                    env={
                        **os.environ,
                        "VITE_API_URL": f"http://127.0.0.1:{port}/api",
                        "TWIGGY_TEST_RUN": name,
                    },
                )
                assert await process.wait() == 0
                assert await db.users.count_documents({}) == 1
                assert await db.orders.count_documents({"status": "CANCELLED"}) == 1
                assert await db.orders.count_documents({"status": "DELIVERED"}) == 1
                print("Verified one browser-created account in the isolated database.")
            finally:
                server.should_exit = True
                await task
                await db.client.drop_database(name)


if __name__ == "__main__":
    asyncio.run(main())
