import asyncio
import secrets
from uuid import uuid4

import pytest
import pytest_asyncio
from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient

from app.config import WebSettings
from app.database import connect
from app.main import create_app

PATH = "/api/auth/register"


def registration():
    return {
        "name": "  Registration Test  ",
        "email": "Registration@Example.com",
        "password": secrets.token_urlsafe(24),
        "city": "Pune",
    }


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def database():
    # Never read a target database name from the environment for tests.
    database_name = "twiggy_test_" + uuid4().hex[:22]
    settings = WebSettings(mongodb_database=database_name)
    async with connect(settings) as db:
        assert db.name == database_name
        try:
            yield settings, db
        finally:
            await db.client.drop_database(database_name)


@pytest_asyncio.fixture(loop_scope="module")
async def api(database, app_lifespan):
    settings, db = database
    app = create_app(settings)
    async with (
        app_lifespan(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client, db


@pytest_asyncio.fixture(loop_scope="module")
async def validation_client():
    # Invalid requests must fail before the handler needs a database connection.
    app = create_app(WebSettings(allowed_origins=["http://localhost:5173"]))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


pytestmark = pytest.mark.asyncio(loop_scope="module")


async def test_concurrent_registration(api):
    client, db = api
    body = registration()
    responses = await asyncio.gather(
        client.post(PATH, json=body),
        client.post(PATH, json={**body, "email": " registration@example.com "}),
    )
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert all(body["password"] not in r.text for r in responses)
    success = next(r for r in responses if r.status_code == 201)
    assert (
        next(r for r in responses if r.status_code == 409).json()["code"]
        == "EMAIL_TAKEN"
    )
    assert await db.users.count_documents({"email": "registration@example.com"}) == 1
    user = await db.users.find_one({"email": "registration@example.com"})
    assert success.json() == {
        "id": str(user["_id"]),
        "name": "Registration Test",
        "email": user["email"],
        "city": "Pune",
    }
    assert "password" not in user
    assert PasswordHasher().verify(user["password_hash"], body["password"])
    assert user["account_type"] == "customer" and not user["preferences_complete"]
    assert user["created_at"].tzinfo and user["preferred_city"] == "Pune"


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"email": "broken"},
        {"city": "Unknown"},
        {"password": "short"},
        {"password": " " * 10},
        {"password": "x" * 129},
        {"account_type": "admin"},
    ],
)
async def test_validation(validation_client, changes):
    client = validation_client
    body = {**registration(), **changes}
    response = await client.post(PATH, json=body)
    assert (
        response.status_code == 422
        and response.json()["code"] == "INVALID_REGISTRATION"
    )
    assert body["password"] not in response.text


async def test_limit_and_cors(validation_client):
    client = validation_client
    headers = {"Origin": "http://localhost:5173"}
    for _ in range(10):
        assert (await client.post(PATH, json={})).status_code == 422
    response = await client.post(PATH, json={}, headers=headers)
    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == headers["Origin"]
    assert PATH in (await client.get("/openapi.json")).json()["paths"]


AUTH = "/api/auth"
HEADERS = {"X-Twiggy": "web"}


async def credentials(client):
    body = {**registration(), "email": uuid4().hex + "@example.com"}
    assert (await client.post(PATH, json=body)).status_code == 201
    return {"email": body["email"].upper(), "password": body["password"]}


async def test_login_rotation_and_revocation(api):
    client, _ = api
    login = await credentials(client)
    result = await client.post(AUTH + "/login", json=login, headers=HEADERS)
    assert result.status_code == 200
    cookie = result.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = result.json()["access_token"]
    first = client.cookies["twiggy_refresh"]
    assert first not in result.text and "password" not in result.text
    auth = {"Authorization": "Bearer " + token}
    me = await client.get(AUTH + "/me", headers=auth)
    assert me.json() == result.json()["user"]
    assert me.json()["email"] == login["email"].lower()
    assert (await client.get(AUTH + "/me")).status_code == 401
    assert (
        await client.get(AUTH + "/me", headers={"Authorization": "Bearer invalid"})
    ).status_code == 401
    assert (await client.post(AUTH + "/refresh", headers=HEADERS)).status_code == 200
    assert first != client.cookies["twiggy_refresh"]
    stale = {**HEADERS, "Cookie": "twiggy_refresh=" + first}
    assert (await client.post(AUTH + "/refresh", headers=stale)).status_code == 401
    assert (await client.post(AUTH + "/logout", headers=HEADERS)).status_code == 204
    assert "twiggy_refresh" not in client.cookies
    assert (await client.get(AUTH + "/me", headers=auth)).status_code == 401
    assert (await client.post(AUTH + "/refresh", headers=HEADERS)).status_code == 401


async def test_login_rejections(api):
    client, _ = api
    login = await credentials(client)
    for headers in [{}, {**HEADERS, "Origin": "https://example.org"}]:
        assert (
            await client.post(AUTH + "/login", json=login, headers=headers)
        ).status_code == 403
    wrong = {**login, "password": "wrong"}
    for body in [wrong, {**wrong, "email": "missing@example.com"}]:
        res = await client.post(AUTH + "/login", json=body, headers=HEADERS)
        assert res.status_code == 401 and res.json()["code"] == "INVALID_CREDENTIALS"
        assert "twiggy_refresh" not in client.cookies


async def test_expired_session(api):
    from datetime import UTC, datetime
    from hashlib import sha256

    client, db = api
    login = await credentials(client)
    response = await client.post(AUTH + "/login", json=login, headers=HEADERS)
    digest = sha256(client.cookies["twiggy_refresh"].encode()).hexdigest()
    await db.sessions.update_one(
        {"token_hash": digest}, {"$set": {"expires_at": datetime.now(UTC)}}
    )
    assert (await client.post(AUTH + "/refresh", headers=HEADERS)).status_code == 401
    auth = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert (await client.get(AUTH + "/me", headers=auth)).status_code == 401
    assert (await client.get("/api/profile", headers=auth)).status_code == 401


async def test_profile_requires_bearer(api):
    client, _ = api
    for headers in [{}, {"Authorization": "Bearer invalid"}]:
        response = await client.get("/api/profile", headers=headers)
        assert response.status_code == 401


async def test_profile_updates(api):
    client, _ = api
    first = await credentials(client)
    other = await credentials(client)

    async def bearer(login):
        r = await client.post(AUTH + "/login", headers=HEADERS, json=login)
        return {"Authorization": "Bearer " + r.json()["access_token"]}

    one = await bearer(first)
    two = await bearer(other)
    path = "/api/profile"
    prefs = path + "/preferences"
    original = (await client.get(path, headers=two)).json()
    for url, change in [(path, {"city": "Pune"}), (prefs, {"budget": 700})]:
        assert (await client.patch(url, json=change)).status_code == 401
        assert (
            await client.patch(
                url, json={**change, "user_id": original["id"]}, headers=one
            )
        ).status_code == 422
    conflict = await client.patch(
        path, json={"email": other["email"], "name": "Wrong"}, headers=one
    )
    assert conflict.status_code == 409
    assert (await client.get(path, headers=one)).json()["name"] == "Registration Test"
    change = {
        "email": "NewEmail@Example.com",
        "name": "  New Name  ",
        "phone": "+919876543210",
        "city": "Delhi",
    }
    r = await client.patch(
        path, headers=one, json=change, params={"user_id": original["id"]}
    )
    assert r.status_code == 200
    assert (
        r.json()["name"] == "New Name" and r.json()["email"] == "newemail@example.com"
    )
    assert r.json()["city"] == "Delhi" and r.json()["phone"] == change["phone"]
    assert "password" not in r.text
    assert (
        await client.post(AUTH + "/login", headers=HEADERS, json=first)
    ).status_code == 401
    await bearer({**first, "email": change["email"]})
    assert (await client.patch(path, headers=one, json={"phone": None})).json()[
        "phone"
    ] is None
    r = await client.patch(prefs, headers=one, json={"diet": "jain"})
    assert not r.json()["preferences_complete"]
    r = await client.patch(
        prefs, headers=one, json={"allergens": ["peanut", "tree_nut"]}
    )
    assert r.json()["preferences_complete"]
    r = await client.patch(prefs, headers=one, json={"budget": 275})
    assert r.json()["budget"] == 275 and r.json()["diet"] == "jain"
    assert r.json()["allergens"] == ["peanut", "tree_nut"]
    assert (await client.get(path, headers=one)).json() == r.json()
    assert (await client.get(path, headers=two)).json() == original
    r = await client.patch(prefs, headers=one, json={"allergens": []})
    assert r.json()["preferences_complete"] and r.json()["allergens"] == []


async def test_invalid_updates(api):
    client, _ = api
    response = await client.post(
        AUTH + "/login", headers=HEADERS, json=await credentials(client)
    )
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    path = "/api/profile"
    before = (await client.get(path, headers=headers)).json()
    for change in [
        {},
        {"email": "invalid"},
        {"name": None},
        {"phone": "123"},
        {"city": "Paris"},
        {"account_type": "admin"},
        {"diet": "veg"},
        {"$set": {"budget": 100}},
    ]:
        assert (
            await client.patch(path, headers=headers, json=change)
        ).status_code == 422
    for change in [
        {},
        {"budget": 0},
        {"budget": 1.5},
        {"budget": True},
        {"allergens": None},
        {"diet": "invalid"},
        {"allergens": ["unknown"]},
        {"allergens": ["egg", "egg"]},
        {"email": "abc@example.com"},
    ]:
        assert (
            await client.patch(path + "/preferences", headers=headers, json=change)
        ).status_code == 422
    assert (await client.get(path, headers=headers)).json() == before


async def test_profile_isolation(api):
    from bson import ObjectId

    client, db = api

    async def account():
        data = await credentials(client)
        login = await client.post(AUTH + "/login", json=data, headers=HEADERS)
        assert login.status_code == 200
        return login.json()["user"], {
            "Authorization": "Bearer " + login.json()["access_token"]
        }

    a, token_a = await account()
    b, token_b = await account()
    # Change only the first isolated test record, after login, to check fresh reads.
    address = {
        "id": "home",
        "label": "Home",
        "house": "1",
        "line": "Test Road",
        "locality": "Test area",
        "city": "Pune",
        "postal": "411001",
        "private_note": "hidden",
    }
    await db.users.update_one(
        {"_id": ObjectId(a["id"])},
        {
            "$set": {
                "diet": "jain",
                "budget": 350,
                "phone": "1234567890",
                "allergens": ["peanut"],
                "preferences_complete": True,
                "addresses": [address],
                "default_address_id": "home",
                "internal_note": "hidden",
            }
        },
    )
    assert (await client.get("/api/addresses")).status_code == 401
    for owner, token, other in [(a, token_a, b), (b, token_b, a)]:
        response = await client.get(
            "/api/profile", params={"user_id": other["id"]}, headers=token
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        result = response.json()
        assert all(result[key] == value for key, value in owner.items())
        assert not any(
            key in response.text
            for key in ("password", "token", "hidden", other["email"])
        )
        assert (
            result["account_type"] == "customer"
            and result["created_at"]
            and result["updated_at"]
        )
        if owner == a:
            assert result["diet"] == "jain" and result["budget"] == 350
            assert result["preferences_complete"] and result["allergens"] == ["peanut"]
            assert result["phone"] == "1234567890"
            assert (
                result["addresses"][0]["id"] == result["default_address_id"] == "home"
            )
        else:
            assert result["diet"] is None and result["budget"] == 500
            assert not result["preferences_complete"] and result["allergens"] == []
            assert result["phone"] is None and result["addresses"] == []
        book = await client.get(
            "/api/addresses", params={"user_id": other["id"]}, headers=token
        )
        assert book.status_code == 200
        assert book.headers["cache-control"] == "no-store"
        assert book.json() == {
            "addresses": result["addresses"],
            "default_address_id": "home" if owner == a else None,
        }
        assert (await client.get(AUTH + "/me", headers=token)).json() == owner
    await client.post(AUTH + "/logout", headers=HEADERS)
    assert (await client.get("/api/profile", headers=token_b)).status_code == 401
    assert (await client.get("/api/addresses", headers=token_b)).status_code == 401
    assert (await client.get("/api/addresses", headers=token_a)).status_code == 200
    assert (await client.get("/api/profile", headers=token_a)).status_code == 200
