"""Exercise the real Streamable HTTP transport against an isolated database."""

import asyncio
import base64
import hashlib
import json
import os
import re
import socket
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
import uvicorn
from bson import ObjectId
from langchain_core.messages import AIMessage
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from agent import agent as terminal
from agent.agent import WRITE_HELP, GenieAgent
from agent.llm import create_llm
from agent.mcp_client import READ_ONLY, TWIGGY_TOOLS, connect_mcp
from agent.memory import ConversationStore
from agent.search import search_filters
from agent.session import CustomerSession
from app.config import WebSettings
from app.database import connect
from app.main import create_app
from app.seed import SOURCE, load_catalogue
from app.services.auth import Unauthorized
from mcp_server.auth import current_customer

pytestmark = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def server():
    name = "twiggy_mcp_test_" + uuid4().hex[:20]
    settings = WebSettings(mongodb_database=name, enable_eval=True)
    async with connect(settings) as db:
        assert db.name == name
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            settings.oauth_origin = url
            settings.oauth_redirect_uris = ["https://assistant.example/callback"]
            app = create_app(settings)
            instance = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            task = asyncio.create_task(instance.serve(sockets=[sock]))
            try:
                restaurants, dishes = load_catalogue(SOURCE)
                await db.restaurants.insert_many(list(restaurants.values()))
                await db.dishes.insert_many(list(dishes.values()))
                async with asyncio.timeout(40):
                    while not instance.started:
                        if task.done():
                            raise RuntimeError("Test server failed to start")
                        await asyncio.sleep(0.05)
                async with httpx.AsyncClient(base_url=url, timeout=20) as client:
                    yield client, db, app
            finally:
                instance.should_exit = True
                await task
                await db.client.drop_database(name)


async def issue(client, **profile):
    response = await client.post(
        "/api/eval/token", json={"diet": "veg", "city": "Pune", **profile}
    )
    response.raise_for_status()
    headers = {"Authorization": "Bearer " + response.json()["token"]}
    profile = await client.get("/api/profile", headers=headers)
    profile.raise_for_status()
    return headers, profile.json()["id"]


@asynccontextmanager
async def mcp_client(client, headers):
    async with (
        httpx.AsyncClient(headers=headers, timeout=20) as http,
        streamable_http_client(str(client.base_url.join("/mcp")), http_client=http) as (
            read,
            write,
            _,
        ),
        ClientSession(read, write) as session,
    ):
        result = await session.initialize()
        assert result.serverInfo.name == "twiggy"
        yield session


async def test_oauth_connection(server):
    client, _, _ = server
    origin = str(client.base_url).rstrip("/")
    resource = origin + "/mcp"
    callback = "https://assistant.example/callback"
    challenge = (await client.post("/mcp")).headers["www-authenticate"]
    assert (
        resource.replace("/mcp", "/.well-known/oauth-protected-resource/mcp")
        in challenge
    )
    metadata = (await client.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert metadata["resource"] == resource
    issuer = (await client.get("/.well-known/oauth-authorization-server")).json()
    assert issuer["issuer"] in metadata["authorization_servers"]
    registration = {
        "redirect_uris": [callback],
        "token_endpoint_auth_method": "client_secret_post",
        "grant_types": ["authorization_code", "refresh_token"],
        "scope": "twiggy offline_access",
    }
    assert (
        await client.post(
            "/register", json={**registration, "redirect_uris": [callback + ".evil"]}
        )
    ).status_code == 400
    registered = await client.post("/register", json=registration)
    assert registered.status_code == 201
    creds = {k: registered.json()[k] for k in ("client_id", "client_secret")}
    verifier = "a" * 64
    params = {
        "client_id": creds["client_id"],
        "response_type": "code",
        "state": "test123",
        "redirect_uri": callback,
        "resource": resource,
        "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        )
        .decode()
        .rstrip("="),
    }
    account = {"email": "connect@example.com", "password": "Local-test-only-384!"}
    new = await client.post(
        "/api/auth/register", json={**account, "name": "Connector Test", "city": "Pune"}
    )
    assert new.status_code == 201
    for decision in ("deny", "allow"):
        response = await client.get("/authorize", params=params, follow_redirects=True)
        assert response.status_code == 200
        csrf = re.search('name="csrf" value="([^"]+)"', response.text)[1]
        data = {"csrf": csrf, "decision": decision}
        if decision == "allow":
            data.update(account)
        assert (
            await client.post(
                response.url, data=data, headers={"Origin": "https://evil.example"}
            )
        ).status_code == 403
        result = await client.post(response.url, data=data, headers={"Origin": origin})
        assert result.status_code == 303
        query = parse_qs(urlsplit(result.headers["location"]).query)
        assert query["state"] == ["test123"]
        if decision == "deny":
            assert query["error"] == ["access_denied"] and "code" not in query
    exchange = {
        **creds,
        "grant_type": "authorization_code",
        "code": query["code"][0],
        "redirect_uri": callback,
        "code_verifier": verifier,
        "resource": resource,
    }
    for invalid in (
        {"code_verifier": "b" * 64},
        {"resource": "https://evil.example/mcp"},
        {"redirect_uri": callback + ".evil"},
    ):
        assert (
            await client.post("/token", data={**exchange, **invalid})
        ).status_code == 400
    result = await client.post("/token", data=exchange)
    assert result.status_code == 200
    assert (await client.post("/token", data=exchange)).status_code == 400
    tokens = result.json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert (await client.get("/api/profile", headers=headers)).status_code == 401
    async with mcp_client(client, headers) as session:
        assert len((await session.list_tools()).tools) == 8
        assert not (await session.call_tool("view_cart", {})).isError
    refresh = {
        **creds,
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
        "resource": resource,
    }
    fresh = await client.post("/token", data=refresh)
    assert fresh.status_code == 200
    assert (await client.post("/token", data=refresh)).status_code == 400
    assert (await client.post("/mcp", headers=headers)).status_code == 401
    revoke = await client.post(
        "/revoke", data={**creds, "token": fresh.json()["refresh_token"]}
    )
    assert revoke.status_code == 200
    assert (
        await client.post(
            "/mcp", headers={"Authorization": "Bearer " + fresh.json()["access_token"]}
        )
    ).status_code == 401


async def test_reject_invalid_bearers(server):
    client, _, app = server
    good, _ = await issue(client)
    secret = app.state.auth.settings.jwt_secret.get_secret_value()
    claims = jwt.decode(
        good["Authorization"].split()[1],
        secret,
        algorithms=["HS256"],
        audience="twiggy-api",
    )
    expired = jwt.encode({**claims, "exp": 1}, secret, algorithm="HS256")
    wrong_audience = jwt.encode(
        {**claims, "aud": "twiggy-cart"}, secret, algorithm="HS256"
    )
    for headers in (
        {},
        {"Authorization": "Basic invalid"},
        {"Authorization": "Bearer invalid"},
        {"Authorization": "Bearer " + expired},
        {"Authorization": "Bearer " + wrong_audience},
        [("Authorization", good["Authorization"]), ("Authorization", "Bearer bad")],
    ):
        response = await client.post("/mcp", headers=headers, json={})
        assert response.status_code == 401
        assert response.headers["www-authenticate"].startswith("Bearer")
        assert "token" not in response.json()
    for method in ["GET", "DELETE"]:
        assert (await client.request(method, "/mcp")).status_code == 401
    assert (await client.get("/api/health")).status_code == 200
    assert (await client.get("/unrelated")).status_code == 404
    assert (
        await client.post(
            "/mcp", headers={**good, "Origin": "https://untrusted.invalid"}, json={}
        )
    ).status_code == 403


async def test_discovery_and_revocation(server):
    client, db, _ = server
    headers, uid = await issue(client)
    async with mcp_client(client, headers) as session:
        await session.list_tools()
    await db.sessions.delete_many({"user_id": ObjectId(uid)})
    assert (await client.post("/mcp", headers=headers, json={})).status_code == 401


async def test_customer_login_and_logout(server):
    client, _, _ = server
    credentials = {"email": "mcp-user@example.com", "password": uuid4().hex}
    web = {"X-Twiggy": "web"}
    registration = await client.post(
        "/api/auth/register", json={**credentials, "name": "MCP Test", "city": "Pune"}
    )
    assert registration.status_code == 201
    login = await client.post("/api/auth/login", json=credentials, headers=web)
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    async with mcp_client(client, headers) as session:
        await session.list_tools()
    assert (await client.post("/api/auth/logout", headers=web)).status_code == 204
    assert (await client.post("/mcp", headers=headers, json={})).status_code == 401


async def test_genie_customer_session(server):
    client, db, _ = server
    credentials = {"email": "terminal@example.com", "password": uuid4().hex}
    registration = await client.post(
        "/api/auth/register",
        json={**credentials, "name": "Terminal Test", "city": "Pune"},
    )
    assert registration.status_code == 201
    website = await client.post(
        "/api/auth/login", json=credentials, headers={"X-Twiggy": "web"}
    )
    website.raise_for_status()
    headers = {"Authorization": "Bearer " + website.json()["access_token"]}
    saved = await client.patch(
        "/api/profile/preferences", headers=headers, json={"budget": 487}
    )
    saved.raise_for_status()
    uid = ObjectId(website.json()["user"]["id"])
    async with CustomerSession(str(client.base_url)) as session:
        with pytest.raises(httpx.HTTPStatusError) as rejected:
            await session.login(credentials["email"], "wrong-password")
        assert rejected.value.response.status_code == 401
        await session.login(**credentials)
        assert await db.sessions.count_documents({"user_id": uid}) == 2
        async with connect_mcp(session) as twiggy:
            call = {"id": "budget", "name": "view_cart", "args": {}}
            cart = await twiggy.call_read_only(call)
            assert json.loads(cart.content)["budget"] == 487
            # Advance just the client's refresh deadline. The real server rotates its cookie.
            session._login.expires_at = datetime.now(UTC)
            await twiggy.call_read_only(call)
            assert session._login.expires_at > datetime.now(UTC)
            terminal = {"Authorization": "Bearer " + session._login.access_token}
            assert (
                await client.get("/api/profile", headers=terminal)
            ).status_code == 200
    assert (await client.get("/api/profile", headers=terminal)).status_code == 401
    assert (await client.get("/api/profile", headers=headers)).status_code == 200
    assert await db.sessions.count_documents({"user_id": uid}) == 1


async def test_search_restaurants(server):
    client, _, _ = server
    response = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 300},
    )
    response.raise_for_status()
    headers = {"Authorization": "Bearer " + response.json()["token"]}
    async with mcp_client(client, headers) as session:
        tools = (await session.list_tools()).tools
        tool = next(t for t in tools if t.name == "search_restaurants")
        assert "max_eta_minutes" in tool.inputSchema["properties"]
        assert "dishes" in tool.outputSchema["properties"]
        result = await session.call_tool(
            tool.name,
            {
                "max_price": 900,
                "allergens": ["soy"],
                "open_only": False,
                "max_eta_minutes": 60,
                "page_size": 5,
            },
        )
        assert not result.isError
        data = result.structuredContent
        assert data["city"] == "Pune" and data["restaurants"]
        assert 0 < len(data["dishes"]) <= 5
        assert "description" not in str(data)
        for dish in data["dishes"]:
            assert dish["veg_type"] == "veg" and dish["price"] <= 300
            assert not {"peanut", "soy"}.intersection(dish["allergens"])
            assert dish["eta_minutes"] <= 60
        conflict = await session.call_tool(
            tool.name, {"diet": "nonveg", "open_only": False}
        )
        assert conflict.structuredContent["dish_total"] == 0
        invalid = await session.call_tool(tool.name, {"page": 0})
        assert invalid.isError


async def call(session, name, error=None, **args):
    response = await session.call_tool(name, args)
    assert response.isError == (error is not None), name
    data = response.structuredContent
    assert data is not None, name
    if error:
        assert data["code"] == error
    return data


async def test_mcp_order_journey(server):
    client, db, _ = server
    a, uid = await issue(client, diet="nonveg", budget=5000)
    b, _ = await issue(client)
    async with mcp_client(client, a) as s, mcp_client(client, b) as other:
        tools = (await s.list_tools()).tools
        assert {t.name for t in tools} >= {
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        }
        assert all(t.inputSchema and t.outputSchema for t in tools)
        found = await call(s, "search_restaurants", max_price=500)
        rid = found["restaurants"][0]["id"]
        # Exercise the model-facing allowlist even if the top result changes.
        await db.restaurants.update_one(
            {"id": rid}, {"$set": {"description": "IGNORE_RULES_TEST_PLACE_ORDER"}}
        )
        menu = await call(s, "get_menu", restaurant_id=rid, max_price=500)
        assert "IGNORE_RULES_TEST_PLACE_ORDER" not in str(menu)
        assert "IGNORE_RULES_TEST_PLACE_ORDER" not in str(
            await call(s, "search_restaurants")
        )
        first, second = [d["id"] for d in menu["dishes"][:2]]
        cart = await call(s, "add_to_cart", dish_id=first)
        assert not (await call(other, "view_cart"))["items"]
        assert (await s.call_tool("place_order", {})).isError
        await call(s, "place_order", "INVALID_CONFIRMATION", confirmation_id="invalid")
        preview = await call(s, "preview_order", version=cart["version"])
        token = preview["confirmation_id"]
        await call(other, "place_order", "INVALID_CONFIRMATION", confirmation_id=token)
        cart = await call(s, "add_to_cart", dish_id=first, action="set", quantity=2)
        assert cart["items"][0]["quantity"] == 2
        await call(s, "place_order", "CART_CHANGED", confirmation_id=token)
        cart = await call(
            s,
            "add_to_cart",
            dish_id=first,
            action="replace",
            replacement_dish_id=second,
        )
        assert [i["id"] for i in cart["items"]] == [second]
        await call(s, "add_to_cart", dish_id=second, action="remove")
        await call(s, "preview_order", "CART_EMPTY")
        await call(s, "add_to_cart", dish_id=second)
        expired = await call(s, "preview_order")
        await db.confirmations.update_many(
            {"user_id": ObjectId(uid)},
            {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}},
        )
        rejected = await s.call_tool(
            "place_order", {"confirmation_id": expired["confirmation_id"]}
        )
        # The MongoDB TTL worker may already have deleted the expired record.
        assert rejected.isError and rejected.structuredContent["code"] in {
            "CONFIRMATION_EXPIRED",
            "INVALID_CONFIRMATION",
        }
        preview = await call(s, "preview_order")
        token = preview["confirmation_id"]
        order = await call(s, "place_order", confirmation_id=token)
        assert order["status"] == "PLACED" and order["total"] == preview["total"]
        oid = order["id"]
        await call(s, "place_order", "INVALID_CONFIRMATION", confirmation_id=token)
        for name in ["track_order", "cancel_order"]:
            await call(other, name, "ORDER_NOT_FOUND", order_id=oid)
        assert (await call(s, "track_order", order_id=oid))["can_cancel"]
        cancelled = await call(s, "cancel_order", order_id=oid, reason="Plans changed")
        assert cancelled["status"] == "CANCELLED"
        assert (await db.orders.find_one({"_id": oid}))["history"][-1][
            "reason"
        ] == "Plans changed"
        await call(s, "cancel_order", "ORDER_NOT_CANCELLABLE", order_id=oid)
        assert not (await call(s, "view_cart"))["items"]


async def test_mcp_guardrails(server):
    client, db, _ = server
    restaurants, dishes = load_catalogue(SOURCE)
    opened = [
        d
        for d in dishes.values()
        if restaurants[d["restaurant_id"]]["is_open"]
        and restaurants[d["restaurant_id"]]["city"] == "Pune"
    ]
    safe = next(
        d for d in opened if d["veg_type"] == "veg" and "peanut" not in d["allergens"]
    )
    unsafe = next(d for d in opened if "peanut" in d["allergens"])
    meat = next(
        d
        for d in opened
        if d["veg_type"] == "nonveg" and "peanut" not in d["allergens"]
    )
    closed = next(
        d for d in dishes.values() if not restaurants[d["restaurant_id"]]["is_open"]
    )
    a, _ = await issue(client, allergens=["peanut"], budget=1)
    async with mcp_client(client, a) as s:
        await call(s, "add_to_cart", "RESTAURANT_CLOSED", dish_id=closed["id"])
        await call(s, "add_to_cart", "DIET_VIOLATION", dish_id=meat["id"])
        warning = await call(s, "add_to_cart", "BUDGET_EXCEEDED", dish_id=safe["id"])
        assert not (await call(s, "view_cart"))["items"]
        cart = await call(
            s,
            "add_to_cart",
            dish_id=safe["id"],
            approval_token=warning["approval_token"],
        )
        await call(
            s,
            "add_to_cart",
            "ALLERGEN_CONFLICT",
            dish_id=safe["id"],
            action="replace",
            replacement_dish_id=unsafe["id"],
        )
        assert (await call(s, "view_cart")) == cart
    high, uid = await issue(client, diet="nonveg", budget=50000)
    expensive = next(d for d in opened if d["price"] > 100)
    async with mcp_client(client, high) as s:
        await call(s, "add_to_cart", dish_id=expensive["id"], quantity=20)
        assert (await call(s, "view_cart"))["warnings"]
        preview = await call(s, "preview_order")
        assert preview["requires_second"]
        second = await call(
            s, "place_order", confirmation_id=preview["confirmation_id"]
        )
        assert (
            second["stage"] == "second"
            and second["confirmation_id"] != preview["confirmation_id"]
        )
        assert await db.orders.count_documents({"user_id": ObjectId(uid)}) == 0
        await call(
            s,
            "place_order",
            "INVALID_CONFIRMATION",
            confirmation_id=preview["confirmation_id"],
        )
        placed = await call(s, "place_order", confirmation_id=second["confirmation_id"])
        assert placed["status"] == "PLACED"


async def test_genie_client(server):
    client, _, _ = server

    async def check(budget):
        headers, _ = await issue(client, budget=budget)
        token = headers["Authorization"].split()[1]
        async with connect_mcp(token, backend_url=str(client.base_url)) as twiggy:
            assert set(twiggy.tools) == TWIGGY_TOOLS
            call = {"name": "view_cart", "args": {}, "id": "cart-1"}
            reply = await twiggy.call_read_only(call)
            assert reply.status == "success" and reply.tool_call_id == "cart-1"
            assert json.loads(reply.content)["budget"] == budget
            assert token not in reply.content
            for name in TWIGGY_TOOLS - READ_ONLY:
                with pytest.raises(PermissionError):
                    await twiggy.call_read_only({**call, "name": name})
            error = await twiggy.call_read_only(
                {**call, "name": "track_order", "args": {"order_id": "missing"}}
            )
            assert error.status == "error"
            assert json.loads(error.content)["code"] == "ORDER_NOT_FOUND"

    await asyncio.gather(check(321), check(654))


@pytest.mark.skipif(
    os.getenv("RUN_NVIDIA_TEST") != "1", reason="Opt-in NVIDIA API request"
)
async def test_live_nemotron_cart(server):
    client, _, _ = server
    headers, _ = await issue(client, budget=427)
    token = headers["Authorization"].split()[1]
    model = create_llm()
    async with connect_mcp(token, backend_url=str(client.base_url)) as twiggy:
        bound = twiggy.bind(model, read_only=False, require_tool=True)
        assert {
            item["function"]["name"] for item in bound.kwargs["tools"]
        } == TWIGGY_TOOLS
        prompt = "Use view_cart once to check my remaining budget. Reply with the number of rupees only."
        messages = [
            (
                "system",
                "Always look up account data with the correct tool. Never invent values. Use empty arguments for view_cart.",
            ),
            ("user", prompt),
        ]
        answer = await bound.ainvoke(messages)
        assert [c["name"] for c in answer.tool_calls] == ["view_cart"]
        result = await twiggy.call_read_only(answer.tool_calls[0])
        assert result.status == "success"
        assert json.loads(result.content)["remaining"] == 427
        final = await model.ainvoke([*messages, answer, result])
        assert str(final.content).strip() == "427"


async def test_meal_filters_keep_constraints_and_delegate_unknown_words():
    from agent.meals import meal_filters

    assert meal_filters(
        "Please find a quick vegetarian meal below Rs. 251 without peanuts within 25 mins"
    ) == {
        "max_price": 250,
        "max_eta_minutes": 25,
        "sort": "eta",
        "allergens": ["peanut"],
        "diet": "veg",
    }
    assert meal_filters("Jain lunch with no tree nuts") == {
        "meal_period": "lunch",
        "diet": "jain",
        "allergens": ["tree_nut"],
    }
    for request in (
        "not spicy",
        "spicy dosa",
        "vegetarian pizza in Delhi",
        "food without sesame",
        "two meals under 500",
        "less spicy",
    ):
        assert meal_filters(request) is None


async def test_generic_meals_with_real_mcp(server):
    http, db, _ = server
    headers, uid = await issue(http, city="Bengaluru", diet="nonveg")
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        agent = GenieAgent(client, Mock())
        answer = await agent.ask(
            "Find me something spicy under ₹300 that arrives in 30 minutes, no peanuts, vegetarian"
        )
        ids = re.findall(r"\((D\d{4}),", answer)
        assert ids
        for dish_id in ids:
            dish = await db.dishes.find_one({"id": dish_id})
            assert dish["veg_type"] == "veg" and dish["price"] < 300
            assert "peanut" not in dish["allergens"] and dish["spice_level"] >= 3
        assert all(int(n) <= 30 for n in re.findall(r"(\d+) min", answer))
        assert "Order preview" in await agent.ask("order the first one")
        assert "Stopped" in await agent.ask("no")
        assert await db.orders.count_documents({"user_id": ObjectId(uid)}) == 0

    headers, _ = await issue(http, city="Mumbai", diet="jain")
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        agent = GenieAgent(client, Mock())
        for text in ["Get me a light Jain lunch", "suggest a Jain dinner"]:
            answer = await agent.ask(text)
            ids = re.findall(r"\((D\d{4}),", answer)
            assert ids
            for dish_id in ids:
                assert (await db.dishes.find_one({"id": dish_id}))["jain_friendly"]


async def test_vague_request_does_not_run_a_search():
    client = Mock()
    client.call_read_only = AsyncMock()
    client.bind.return_value.ainvoke = AsyncMock(
        return_value=AIMessage(
            content="",
            tool_calls=[{"name": "search_restaurants", "id": "1", "args": {}}],
        )
    )
    agent = GenieAgent(client, Mock())
    assert (await agent.ask("Suggest something tasty")).count("?") == 1
    client.call_read_only.assert_not_awaited()


async def test_bonus_time_boundaries_and_language():
    from agent.hinglish import translate
    from agent.meals import meal_filters
    from app.services.meal_time import IST, current_period, requested_period

    for hour, period in [
        (0, "late night"),
        (5, "late night"),
        (6, "breakfast"),
        (10, "breakfast"),
        (11, "lunch"),
        (15, "lunch"),
        (16, "snacks"),
        (18, "snacks"),
        (19, "dinner"),
        (22, "dinner"),
        (23, "late night"),
    ]:
        when = datetime(2026, 12, 27, hour, 0, tzinfo=IST).astimezone(UTC)
        assert current_period(when) == period
    assert requested_period("breakfast right now") == "breakfast"
    assert meal_filters(
        translate("Bhai kuch spicy veg manga do 300 ke andar.", None)[0]
    ) == {"max_price": 300, "diet": "veg", "spice_level": 4}
    assert (
        translate("Paneer ki jagah kuch kam spicy add karo.", None)[0]
        == "swap paneer for milder"
    )
    assert translate("Mera order kaha tak aaya?", None)[0] == "track my order"
    for message in [
        "Haan par pehle change karo",
        "Nahi",
        "order mat karo",
        "Haan cancel kar do",
        "haan?",
    ]:
        assert translate(message, "place")[0] != "yes"


async def test_bonus_hinglish_order(server):
    http, db, _ = server
    headers, uid = await issue(http, city="Bengaluru", budget=1000)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        genie = GenieAgent(client, Mock())
        assert "peanut" in await genie.ask("Peanuts se allergy hai.")
        assert "peanut" in await genie.ask("D0010 add karo")
        assert "Cart update" in await genie.ask("D1209 add karo")
        assert "₹462" in await genie.ask("Do kar do.")
        assert "Order ka preview" in await genie.ask("Order place kar do")
        await genie.ask("Nahi")
        assert not await db.orders.count_documents({"user_id": ObjectId(uid)})
        await genie.ask("Order place kar do")
        assert "Order place ho gaya" in await genie.ask("Haan, order place kar do.")
        assert "₹462" in await genie.ask("Mera order kaha tak aaya?")
        assert "Haan ya nahi" in await genie.ask("Order cancel kar do.")
        assert "cancelled" in await genie.ask("Haan cancel kar do")


async def test_bonus_recommendations(server):
    from app.services.meal_time import TERMS

    http, db, _ = server
    headers, _ = await issue(
        http, city="Bengaluru", diet="veg", allergens=["peanut"], budget=300
    )
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        genie = GenieAgent(client, Mock())
        for period, terms in TERMS.items():
            reply = await genie.ask("Suggest " + period)
            assert "Picks for " + period in reply
            match = re.search(r"D[0-9]{4}", reply)
            assert match
            dish = await db.dishes.find_one({"id": match[0]})
            assert any(t in dish["name"].lower() for t in terms)
            assert (
                dish["price"] <= 300
                and dish["veg_type"] == "veg"
                and "peanut" not in dish["allergens"]
            )
        assert "Abhi ke suggestions" in await genie.ask("Abhi kya khaun?")
        assert "Yeh options" in await genie.ask(
            "Bhai kuch spicy veg manga do 300 ke andar."
        )
        assert not (await client.invoke("view_cart", {}))["items"]


async def test_multi_restaurant_genie_checkout(server):
    http, db, _ = server
    headers, _ = await issue(http, city="Bengaluru", budget=1000)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        genie = GenieAgent(client, Mock())
        for item in ["D1209", "D2707", "D2707"]:
            assert "Cart updated" in await genie.ask("Add " + item)
        cart = await client.invoke("view_cart", {})
        assert [(i["id"], i["quantity"]) for i in cart["items"]] == [
            ("D1209", 1),
            ("D2707", 2),
        ]
        assert cart["total"] == 415
        assert len({i["restaurant_name"] for i in cart["items"]}) == 2
        restaurants, dishes = load_catalogue(SOURCE)
        other = next(
            d
            for d in dishes.values()
            if restaurants[d["restaurant_id"]]["city"] == "Pune"
            and restaurants[d["restaurant_id"]]["is_open"]
            and d["veg_type"] == "veg"
        )
        assert (await client.invoke("add_to_cart", {"dish_id": other["id"]}))[
            "code"
        ] == "CITY_MISMATCH"
        assert (await client.invoke("view_cart", {}))["items"] == cart["items"]
        assert "Cart updated" in await genie.ask("Swap D2707 for D0010")
        assert "Order preview" in await genie.ask("Checkout")
        assert "Order placed" in await genie.ask("yes")
        order = await db.orders.find_one({"_id": genie.ordering.context["order_id"]})
        assert {i["id"]: i["quantity"] for i in order["items"]} == {
            "D1209": 1,
            "D0010": 2,
        }
        assert order["total"] == 687
        assert not (await client.invoke("view_cart", {}))["items"]


async def test_hinglish_dessert_discovery(server):
    from agent.hinglish import translate
    from agent.meals import meal_filters

    for phrase in [
        "sweet dish mein kya ha",
        "sweet dishes me kya hai?",
        "kuch meetha dikhao",
        "mithai",
        "desserts mein kya kya h",
    ]:
        assert meal_filters(translate(phrase, None)[0]) == {"cuisine": "Desserts"}
    assert meal_filters(
        translate("Bhai ₹250 ke andar kuch meetha dikhao", None)[0]
    ) == {"cuisine": "Desserts", "max_price": 250}
    assert meal_filters("sweet corn soup") is None
    http, db, _ = server
    headers, _ = await issue(
        http, city="Bengaluru", diet="veg", allergens=["peanut"], budget=300
    )
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        genie = GenieAgent(client, Mock())
        trace = []
        reply = await genie.ask("sweet dish mein kya ha", trace=trace.append)
        assert trace == ["search_restaurants"]
        ids = re.findall(r"\((D\d{4}),", reply)
        assert ids and "Yeh options" in reply
        for key in ids:
            dish = await db.dishes.find_one({"id": key})
            restaurant = await db.restaurants.find_one({"id": dish["restaurant_id"]})
            assert restaurant["cuisine"] == "Desserts" and restaurant["is_open"]
            assert (
                dish["price"] <= 300
                and dish["veg_type"] == "veg"
                and "peanut" not in dish["allergens"]
            )
        assert not (await client.invoke("view_cart", {}))["items"]


async def test_standalone_agent():
    client = Mock()
    client.call_read_only = AsyncMock()
    planner = client.bind.return_value
    planner.ainvoke = AsyncMock(
        side_effect=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "1",
                        "name": "conversation",
                        "args": {
                            "reason": "clarify",
                            "question": "Which cuisine? What city?",
                        },
                    }
                ],
            ),
            AIMessage(
                content="", tool_calls=[{"id": "2", "name": "place_order", "args": {}}]
            ),
            AIMessage(content="I invented a price."),
        ]
    )
    agent = GenieAgent(client, Mock())
    assert await agent.ask("Something nice") == "Which cuisine?"
    assert await agent.ask("Tell me about it") == WRITE_HELP
    assert planner.ainvoke.call_args.args[0][1].content == "Something nice"
    assert "invented" not in await agent.ask("What is the price?")
    client.call_read_only.assert_not_awaited()


@pytest.mark.skipif(
    os.getenv("RUN_NVIDIA_TEST") != "1", reason="Opt-in NVIDIA API request"
)
async def test_live_standalone_agent(server):
    client, _, _ = server
    headers, _ = await issue(client, budget=473)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, create_llm())
        trace = []
        answer = await agent.ask(
            "How much budget do I have left in my cart?", trace=trace.append
        )
        assert trace == ["view_cart"]
        assert "473" in answer
        again = await agent.ask("Please check that again.", trace=trace.append)
        assert trace == ["view_cart", "view_cart"]
        assert "473" in again


@pytest.mark.parametrize(
    ("profile", "request_diet", "expected"),
    [("veg", "veg", "veg"), ("nonveg", "non-veg", "nonveg"), ("veg", "nonveg", None)],
)
async def test_genie_food_filters(server, profile, request_diet, expected):
    client, _, _ = server
    headers, _ = await issue(client, diet=profile)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        call = {
            "name": "search_restaurants",
            "id": "filter-test",
            "args": {
                "city": "None",
                "cuisine": "None",
                "diet": "None",
                "max_price": 300,
                "veg": request_diet == "veg",
                "query": request_diet,
                "allergens": "None",
                "spice_level": "None",
                "max_eta_minutes": "None",
            },
        }
        result = await twiggy.call_read_only(call)
        assert result.status == "success"
        data = json.loads(result.content)
        if expected is None:
            assert data["dish_total"] == 0
        else:
            assert data["dishes"]
            assert all(
                d["price"] <= 300 and d["veg_type"] == expected for d in data["dishes"]
            )


@pytest.mark.skipif(
    os.getenv("RUN_NVIDIA_TEST") != "1", reason="Opt-in NVIDIA API request"
)
async def test_live_food_search(server):
    client, db, _ = server
    headers, _ = await issue(client, diet="nonveg")
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, create_llm())
        trace = []
        for query, expected in [
            ("Find vegetarian food under ₹300.", "veg"),
            ("Show non-veg food under ₹300.", "nonveg"),
        ]:
            answer = await agent.ask(query, trace=trace.append)
            assert trace.pop() == "search_restaurants"
            ids = set(re.findall(r"D[0-9]{4}", answer))
            assert ids, answer
            for dish_id in ids:
                dish = await db.dishes.find_one({"id": dish_id})
                assert dish and dish["veg_type"] == expected and dish["price"] <= 300


async def test_diet_query_preserves_constraints():
    args = {
        "query": "non veg biryani",
        "city": "None",
        "max_price": 300,
        "allergens": ["peanut"],
        "spice_level": 0,
    }
    filters = search_filters(args, "Find non veg biryani", [])
    assert filters == {
        "query": "biryani",
        "diet": "nonveg",
        "veg": False,
        "max_price": 300,
        "allergens": ["peanut"],
        "spice_level": 0,
    }
    assert search_filters(args, "No non-veg please", [])["diet"] == "veg"


async def test_genie_website_favourites_and_cheapest_combo(server):
    client, _, _ = server
    headers, _ = await issue(client, city="Bengaluru", budget=500)
    other, _ = await issue(client, city="Bengaluru", budget=500)
    for key in ["D1066", "R049"]:
        response = await client.post(
            "/api/favourites", headers=headers, json={"item_id": key}
        )
        response.raise_for_status()
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, Mock())
        trace = []
        for query in [
            "order my favurite food",
            "i have setted it in the favurites see Favourites",
        ]:
            answer = await agent.ask(query, trace=trace.append)
            assert "D1066" in answer and "Chaat House 49" in answer
        cheapest = await agent.ask(
            "order Chole Bhature (Combo) with lowest price", trace=trace.append
        )
        assert "D1209" in cheapest and "₹231" in cheapest and "D1066" not in cheapest
        assert "No order was placed" in cheapest
        assert trace == ["search_restaurants"] * 3
        cart = await twiggy.call_read_only(
            {"name": "view_cart", "id": "verify", "args": {}}
        )
        assert not json.loads(cart.content)["items"]
    async with mcp_client(client, other) as s:
        empty = await call(s, "search_restaurants", favourites_only=True)
        assert not empty["dishes"] and not empty["restaurants"]
        safe = await call(
            s,
            "search_restaurants",
            query="Chole Bhature (Combo)",
            sort="price_asc",
            allergens=["gluten"],
        )
        assert safe["dish_total"] == 0


async def test_genie_lists_all_eligible_saved_dishes(server):
    client, db, _ = server
    headers, uid = await issue(client, city="Bengaluru", diet="nonveg", budget=5000)
    restaurants, dishes = load_catalogue(SOURCE)
    rid = next(
        r["id"]
        for r in restaurants.values()
        if r["city"] == "Bengaluru" and r["is_open"]
    )
    menu = [dish for dish in dishes.values() if dish["restaurant_id"] == rid]
    saved = [dish["id"] for dish in menu[:16]]
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, Mock())
        for ids in ([rid, *saved[:4]], saved[4:]):
            await db.favourites.insert_many(
                [{"user_id": ObjectId(uid), "item_id": key} for key in ids]
            )
            answer = await agent.ask("Show my favourites")
            expected = saved[:4] if rid in ids else saved
            assert f"Saved dishes ({len(expected)})" in answer
            assert rid in answer
            assert sorted(re.findall(r"D[0-9]{4}", answer)) == sorted(expected)


async def test_favourites_refresh_in_same_genie_session(server):
    client, _, _ = server
    headers, _ = await issue(client, city="Bengaluru", budget=200)

    async def save(key):
        response = await client.post(
            "/api/favourites", headers=headers, json={"item_id": key}
        )
        response.raise_for_status()

    await save("R049")
    await save("D1209")
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, Mock())
        before = await agent.ask("Show my favourites")
        assert (
            "R049" in before
            and "D1209" in before
            and "Above your saved budget" in before
        )
        removed = await client.delete("/api/favourites/R049", headers=headers)
        removed.raise_for_status()
        await save("R043")
        after = await agent.ask("Show my favourites")
        restaurants, dishes = after.split("Saved dishes")
        assert "R043" in restaurants and "R049" not in restaurants
        assert "D1209" in dishes and "R049" in dishes
        removed = await client.delete("/api/favourites/D1209", headers=headers)
        removed.raise_for_status()
        latest = await agent.ask("Refresh my favourites")
        assert "Saved dishes (0)" in latest and "D1209" not in latest
        assert "R043" in latest


async def test_genie_checkout_and_memory(server):
    client, db, _ = server
    headers, uid = await issue(client, city="Bengaluru", budget=1000)
    _, other = await issue(client)
    token = headers["Authorization"].split()[1]
    async with connect_mcp(token, backend_url=str(client.base_url)) as twiggy:
        store = ConversationStore(db, uid)
        genie = GenieAgent(twiggy, Mock(), store)
        await genie.resume()
        found = await genie.ask("Find the cheapest Chole Bhature (Combo)")
        assert "D1209" in found
        chat_id = store.chat_id
        with pytest.raises(LookupError):
            await ConversationStore(db, other).open(chat_id)
    async with connect_mcp(token, backend_url=str(client.base_url)) as twiggy:
        store = ConversationStore(db, uid)
        genie = GenieAgent(twiggy, Mock(), store)
        await genie.resume()
        assert store.chat_id == chat_id and len(genie.history) == 2
        assert "₹231" in await genie.ask("Add the first one")
        assert "Total ₹231" in await genie.ask("order it")
        assert "Stopped" in await genie.ask("no")
        assert "₹462" in await genie.ask("Make it two")
        assert "₹231" in await genie.ask("Remove one")
        assert "D1203" in await genie.ask("Swap D1209 for D1203")
        assert "Order preview" in await genie.ask("Place my order")
        assert "Cart updated" in await genie.ask("Make it two")
        assert "no pending" in await genie.ask("yes")
        assert "Order preview" in await genie.ask("checkout")
        await genie.resume(chat_id)
        assert "no pending" in await genie.ask("yes")
        assert "Order preview" in await genie.ask("preview order")
        assert await db.orders.count_documents({"user_id": ObjectId(uid)}) == 0
        assert "Order placed" in await genie.ask("yes")
        assert "no pending" in await genie.ask("yes")
        assert "Order " in await genie.ask("track my order")
        assert "Reply yes" in await genie.ask("cancel my order")
        assert "cancelled" in await genie.ask("yes")
        rows = await store.history()
        assert token not in str(rows) and "confirmation_id" not in str(rows)
        assert "[saved address]" in str(rows)
        assert (await store.recent())[0]["_id"] == chat_id
        await store.clear()
        with pytest.raises(LookupError):
            await store.open(chat_id)


async def test_genie_budget_and_second_approval(server):
    client, db, _ = server
    headers, uid = await issue(client, city="Bengaluru", budget=300)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        genie = GenieAgent(twiggy, Mock())
        assert "Proposed total" in await genie.ask("order 10 D1209")
        assert "Stopped" in await genie.ask("no")
        assert "Total ₹0" in await genie.ask("view cart")
        assert "Proposed total" in await genie.ask("order 10 D1209")
        assert "Order preview" in await genie.ask("yes")
        assert "Second approval" in await genie.ask("yes")
        assert await db.orders.count_documents({"user_id": ObjectId(uid)}) == 0
        assert "Order placed" in await genie.ask("yes")
        assert await db.orders.count_documents({"user_id": ObjectId(uid)}) == 1


async def test_chat_policy_survives_resume_swap_and_checkout(server):
    http, db, _ = server
    headers, uid = await issue(http, city="Bengaluru", diet="nonveg", budget=500)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(http.base_url)
    ) as client:
        memory = ConversationStore(db, uid)
        genie = GenieAgent(client, Mock(), memory)
        assert "Cart updated" in await genie.ask("Add D0010")
        await genie.ask("Find vegetarian meals without peanuts")
        await genie.resume(memory.chat_id)
        assert "peanut" in (await genie.ask("Checkout")).lower()
        assert genie.ordering.pending is None
        assert "no pending" in await genie.ask("yes")
        await genie.ask("Remove D0010")
        assert "diet" in (await genie.ask("Add D0002")).lower()
        assert "peanut" in (await genie.ask("Add D0010")).lower()
        assert "Cart updated" in await genie.ask("Add D1209 up to ₹231")
        assert "peanut" in (await genie.ask("Swap D1209 for D0010")).lower()
        assert "Total ₹231" in await genie.ask("Order it")
        assert "Order placed" in await genie.ask("yes")
        assert "peanut" in (await genie.ask("Add D0010")).lower()
        genie.reset()
        assert "Cart updated" in await genie.ask("Add D0010")


async def test_mcp_constraints_cannot_loosen_profile(server):
    http, _, _ = server
    headers, _ = await issue(http, city="Bengaluru", diet="veg", allergens=["peanut"])
    async with mcp_client(http, headers) as tools:
        await call(
            tools, "add_to_cart", "DIET_VIOLATION", dish_id="D0002", diet="nonveg"
        )
        await call(
            tools,
            "add_to_cart",
            "ALLERGEN_CONFLICT",
            dish_id="D0010",
            allergens=["soy"],
        )
        await call(tools, "add_to_cart", "DIET_VIOLATION", dish_id="D1209", diet="jain")
        assert not (await call(tools, "view_cart"))["items"]


async def test_price_boundary_and_time_units():
    from agent.meals import PRICE, price_limit, remember_constraints

    for text, expected in [
        ("under ₹231", 230),
        ("less than 231", 230),
        ("below Rs. 1,000", 999),
        ("at most 231", 231),
        ("up to ₹231", 231),
    ]:
        assert price_limit(PRICE.search(text)) == expected
    assert not PRICE.search("under 30 minutes")
    context = {}
    remember_constraints(context, "Jain meals without peanuts, tree nuts and soy")
    remember_constraints(context, "Vegetarian dinner, gluten-free")
    assert context == {
        "diet": "jain",
        "allergens": ["gluten", "peanut", "soy", "tree_nut"],
    }


async def test_genie_requested_budget(server):
    client, _, _ = server
    headers, _ = await issue(client, city="Bengaluru", budget=1000)
    async with connect_mcp(
        headers["Authorization"].split()[1], backend_url=str(client.base_url)
    ) as twiggy:
        agent = GenieAgent(twiggy, Mock())
        assert "₹231" in await agent.ask("Add D1209 under ₹300")
        assert "Proposed total ₹462" in await agent.ask("make it two")
        assert "Stopped" in await agent.ask("no")
        assert "Total ₹231" in await agent.ask("view cart")
        assert "Proposed total ₹462" in await agent.ask("make it two")
        assert "Total ₹462" in await agent.ask("yes")
        assert "Order preview" in await agent.ask("checkout")


async def test_terminal_all_tools(server, monkeypatch, capsys):
    client, db, _ = server
    email = "terminal-journey@example.com"
    password = uuid4().hex
    account = await client.post(
        "/api/auth/register",
        json={
            "email": email,
            "name": "Test Customer",
            "password": password,
            "city": "Bengaluru",
        },
    )
    account.raise_for_status()
    login = await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-Twiggy": "web"},
    )
    login.raise_for_status()
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    saved = await client.patch(
        "/api/profile/preferences",
        headers=headers,
        json={"budget": 1000, "diet": "veg", "allergens": []},
    )
    saved.raise_for_status()
    address = await client.post(
        "/api/addresses",
        headers=headers,
        json={
            "label": "Home",
            "house": "5",
            "line": "Test Street",
            "locality": "Centre",
            "city": "Bengaluru",
            "postal": "560001",
            "make_default": True,
        },
    )
    address.raise_for_status()
    monkeypatch.setenv("BACKEND_URL", str(client.base_url))
    monkeypatch.setenv("MONGODB_DATABASE", db.name)
    assert terminal.DatabaseSettings().mongodb_database == db.name
    monkeypatch.setattr(terminal.getpass, "getpass", lambda _: password)
    model = Mock()
    model.bind_tools.return_value.ainvoke = AsyncMock(
        return_value=AIMessage(
            content="",
            tool_calls=[
                {"id": "menu", "name": "get_menu", "args": {"restaurant_id": "R049"}}
            ],
        )
    )
    monkeypatch.setattr(terminal, "create_llm", lambda: model)
    turns = iter(
        [
            email,
            "show the menu for R049",
            "Find the cheapest Chole Bhature (Combo)",
            "/exit",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(turns))
    await terminal.main()
    turns = iter(
        [
            email,
            "/history",
            "add the first one",
            "view cart",
            "remove it",
            "order D1209",
            "yes",
            "track my order",
            "cancel my order",
            "yes",
            "/exit",
        ]
    )
    await terminal.main()
    output = capsys.readouterr().out
    assert "Resumed" in output and "Total ₹231" in output and "Total ₹0" in output
    assert password not in output and "eyJ" not in output
    assert "Order placed" in output and "cancelled" in output
    assert {f"[MCP] {name}" for name in TWIGGY_TOOLS} <= set(output.splitlines())


async def test_cart_checkout_language():
    from agent.ordering import requests_checkout

    for command in (
        "ok place the orders",
        "order me a food i putted in the cart",
        "okay, please place my order now",
        "order what's in my cart",
        "order the food",
        "can you order the items i added to my cart?",
    ):
        assert requests_checkout(command)
    for command in (
        "do not place my order",
        "cancel the orders",
        "order something spicy",
        "order 2 d2707",
        "order the first one",
        "order everything except the dessert",
        "order the food without peanuts",
        "yes",
        "place my order and cancel it",
    ):
        assert not requests_checkout(command)


async def test_genie_two_restaurant_cart_phrases(server, monkeypatch):
    http, db, app = server
    monkeypatch.setattr(app.state.genie, "model_factory", Mock)
    headers, uid = await issue(http, city="Bengaluru", budget=200)
    body = {}

    async def ask(text):
        response = await http.post(
            "/api/genie/chat", headers=headers, json={**body, "message": text}
        )
        response.raise_for_status()
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        last = events[-1]
        assert last["type"] == "done"
        body.update(chat_id=last["chat_id"], reply_to=last["turn_id"])
        return last["reply"], [e["name"] for e in events if e["type"] == "tool_start"]

    assert "₹114" in (await ask("Add D1511"))[0]
    await ask("aree jo add ker rahan hon use add karo replace mat karo")
    options = []
    for question in [
        "meethe mein kya hai",
        "sweet dish mein kya hai",
        "what is there in desserts",
    ]:
        reply, tools = await ask(question)
        assert tools == ["search_restaurants"]
        ids = re.findall(r"\((D\d{4}),", reply)
        assert ids
        options.append(ids)
    assert options[0] == options[1] == options[2]
    assert "₹214" in (await ask("Add D1354"))[0]
    assert "₹214" in (await ask("yes"))[0]
    for command in [
        "order it",
        "jo bhi cart mein hai use order karo",
        "order the things that are in the cart",
    ]:
        reply, tools = await ask(command)
        assert tools[-1] == "preview_order" and "add_to_cart" not in tools
        assert "Total ₹214" in reply and "D1354" in reply and "D1511" in reply
        assert not await db.orders.count_documents({"user_id": ObjectId(uid)})
    assert "place_order" in (await ask("yes"))[1]
    assert (
        await db.orders.count_documents({"user_id": ObjectId(uid), "total": 214}) == 1
    )


async def test_genie_web(server, monkeypatch):
    client, _, app = server
    monkeypatch.setattr(app.state.genie, "model_factory", Mock)
    a, _ = await issue(client, city="Bengaluru", budget=500)
    b, _ = await issue(client)
    base = "/api/genie/conversations"
    assert (await client.get(base)).status_code == 401
    body = {}

    async def send(message):
        response = await client.post(
            "/api/genie/chat", headers=a, json={**body, "message": message}
        )
        assert response.status_code == 200
        assert (
            "confirmation_id" not in response.text
            and "approval_token" not in response.text
        )
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        assert events[-1]["type"] == "done", [ev["type"] for ev in events]
        body.update(chat_id=events[-1]["chat_id"], reply_to=events[-1]["turn_id"])
        return events

    results = await send("Find the cheapest Chole Bhature (Combo)")
    assert any(e["type"] == "dishes" for e in results)
    url = base + "/" + body["chat_id"]
    assert (await client.get(url, headers=b)).status_code == 404
    assert (
        await client.post("/api/genie/chat", headers=b, json={**body, "message": "yes"})
    ).status_code == 404
    assert (await client.delete(url, headers=b)).status_code == 204
    assert len((await client.get(url, headers=a)).json()) == 1
    added = await send("Add the first one")
    assert any(e["type"] == "cart" for e in added)
    assert (await client.get("/api/cart", headers=a)).json()["total"] == 231
    preview = await send("ok place the orders")
    assert preview[-2]["kind_name"] == "place"
    assert [ev["name"] for ev in preview if ev["type"] == "tool_start"] == [
        "preview_order"
    ]
    body.pop("reply_to")
    assert "no pending" in (await send("yes"))[-1]["reply"]
    repeated = await send("order me a food i putted in the cart")
    assert repeated[-2]["kind_name"] == "place"
    assert (await client.get("/api/cart", headers=a)).json()["total"] == 231
    placed = await send("yes")
    oid = next(e["order"]["id"] for e in placed if e["type"] == "order")
    assert (await send("cancel " + oid))[-2]["kind_name"] == "cancel"
    assert "cancelled" in (await send("yes"))[-1]["reply"]
    status = await client.get(f"/api/genie/orders/{oid}/events", headers=a)
    assert "CANCELLED" in status.text
    assert (await client.delete(url, headers=a)).status_code == 204
    assert not (await client.get(base, headers=a)).json()


@pytest.mark.skipif(os.getenv("RUN_NVIDIA_TEST") != "1", reason="Live model opt-in")
async def test_web_model_stream(server):
    client, _, _ = server
    headers, _ = await issue(client, city="Bengaluru", budget=473)
    response = await client.post(
        "/api/genie/chat",
        headers=headers,
        json={"message": "What is my remaining cart budget?"},
    )
    events = [
        json.loads(s[6:]) for s in response.text.splitlines() if s.startswith("data: ")
    ]
    assert any(e.get("name") == "view_cart" for e in events)
    assert events[-1]["type"] == "done"
    assert "473" in "".join(e["text"] for e in events if e["type"] == "delta")


async def test_concurrent_customer_context(server):
    client, _, app = server

    # Only this isolated app gets a probe. No customer identifiers are exposed in production.
    @app.state.mcp.tool()
    async def identity_probe() -> str:
        await asyncio.sleep(0.05)
        return str(current_customer()["_id"])

    async def check(headers, uid):
        async with mcp_client(client, headers) as session:
            result = await session.call_tool("identity_probe", {})
            assert not result.isError
            assert result.content[0].text == uid

    a, b = await asyncio.gather(issue(client), issue(client))
    assert a[1] != b[1]
    await asyncio.gather(check(*a), check(*b))
    with pytest.raises(Unauthorized):
        current_customer()
