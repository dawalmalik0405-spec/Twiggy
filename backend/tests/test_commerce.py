import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.config import WebSettings
from app.database import connect
from app.main import create_app
from app.seed import SOURCE, load_catalogue

pytestmark = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def commerce(app_lifespan):
    name = "twiggy_flow_" + uuid4().hex[:22]
    settings = WebSettings(
        mongodb_database=name, enable_eval=True, order_simulation_speed=1
    )
    app = create_app(settings)
    async with connect(settings) as db:
        assert db.name == name
        try:
            restaurants, dishes = load_catalogue(SOURCE)
            await db.restaurants.insert_many(list(restaurants.values()))
            await db.dishes.insert_many(list(dishes.values()))
            async with (
                app_lifespan(app),
                AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test/api/"
                ) as client,
            ):
                yield client, db, restaurants, dishes
        finally:
            await db.client.drop_database(name)


async def account(client, **values):
    profile = {"diet": "nonveg", "city": "Pune", "allergens": [], **values}
    response = await client.post("eval/token", json=profile)
    assert response.status_code == 200
    assert list(response.json()) == ["token"]
    return {"Authorization": "Bearer " + response.json()["token"]}


def pick(data, *, opened=True, other=None):
    _, _, restaurants, dishes = data
    return next(
        d
        for d in dishes.values()
        if restaurants[d["restaurant_id"]]["city"] == "Pune"
        and restaurants[d["restaurant_id"]]["is_open"] == opened
        and d["restaurant_id"] != other
    )


async def test_health_and_eval(commerce):
    c, _, _, _ = commerce
    assert (await c.get("health")).json() == {"status": "ok"}
    assert (await c.get("health/ready")).json() == {"status": "ready"}
    assert (await c.get("orders")).status_code == 401
    assert (
        await c.post("eval/token", json={"city": "Pune", "diet": "invalid"})
    ).status_code == 422
    assert (
        await c.post(
            "eval/token", json={"city": "Pune", "diet": "veg", "budget": False}
        )
    ).status_code == 422
    assert (
        "/api/eval/token"
        not in create_app(WebSettings(enable_eval=False)).openapi()["paths"]
    )
    users = set()
    for diet in ("jain", "veg", "eggetarian", "nonveg"):
        h = await account(c, diet=diet, allergens=["peanut"])
        p = (await c.get("profile", headers=h)).json()
        assert p["diet"] == diet and p["allergens"] == ["peanut"] and p["budget"] == 500
        assert p["addresses"][0]["city"] == "Pune" and p["default_address_id"]
        users.add(p["id"])
    assert len(users) == 4


async def test_search_and_safety(commerce):
    c, _, rs, ds = commerce
    h = await account(c, diet="veg", allergens=["peanut"], budget=5000)
    assert len((await c.get("cities", headers=h)).json()["cities"]) == 6
    for path in ("search", "restaurants", "dishes"):
        response = await c.get(
            path,
            params={"max_price": 300, "open_only": True, "max_eta": 100},
            headers=h,
        )
        assert response.status_code == 200
        result = response.json()
        assert result["total"] > 0 and "description" not in response.text
        for d in result.get("dishes", []):
            assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
            assert d["price"] <= 300 and d["eta_minutes"] <= 100
    for reason, d in [
        (
            "RESTAURANT_CLOSED",
            next(d for d in ds.values() if not rs[d["restaurant_id"]]["is_open"]),
        ),
        (
            "ALLERGEN_CONFLICT",
            next(
                d
                for d in ds.values()
                if rs[d["restaurant_id"]]["is_open"] and "peanut" in d["allergens"]
            ),
        ),
        (
            "DIET_VIOLATION",
            next(
                d
                for d in ds.values()
                if rs[d["restaurant_id"]]["is_open"]
                and d["veg_type"] != "veg"
                and "peanut" not in d["allergens"]
            ),
        ),
    ]:
        response = await c.post("cart/items", json={"dish_id": d["id"]}, headers=h)
        assert response.json()["code"] == reason
    assert not (await c.get("cart", headers=h)).json()["items"]


async def test_profile_isolation_favourites_and_budget(commerce):
    c, _, _, _ = commerce
    a, b = await account(c, budget=1), await account(c, budget=1)
    d = pick(commerce)
    for item in [d["id"], d["restaurant_id"], d["id"]]:
        assert (
            await c.post("favourites", headers=a, json={"item_id": item})
        ).status_code == 200
    assert (await c.delete("favourites/" + d["id"], headers=b)).status_code == 200
    saved = (await c.get("favourites", headers=a)).json()
    assert len(saved["restaurants"]) == len(saved["dishes"]) == 1
    assert not (await c.get("favourites", headers=b)).json()["dishes"]
    body = {"dish_id": d["id"], "version": 0}
    warning = (await c.post("cart/items", json=body, headers=a)).json()
    assert (
        warning["code"] == "BUDGET_EXCEEDED" and warning["proposed_total"] == d["price"]
    )
    assert not (await c.get("cart", headers=a)).json()["items"]
    body["approval_token"] = warning["approval_token"]
    assert (await c.post("cart/items", json=body, headers=b)).status_code == 409
    assert (await c.post("cart/items", json=body, headers=a)).status_code == 200
    assert (await c.post("cart/items", json=body, headers=a)).status_code == 409
    assert (await c.get("profile", headers=a)).json()["budget"] == 1
    assert not (await c.get("cart", headers=b)).json()["items"]
    other = pick(commerce, other=d["restaurant_id"])
    replacement = {"dish_id": other["id"]}
    warning = (await c.post("cart/items", headers=a, json=replacement)).json()
    assert warning["code"] == "BUDGET_EXCEEDED"
    assert warning["proposed_total"] == d["price"] + other["price"]
    replacement["approval_token"] = warning["approval_token"]
    combined = (await c.post("cart/items", headers=a, json=replacement)).json()
    assert [line["id"] for line in combined["items"]] == [d["id"], other["id"]]
    remaining = (await c.delete("cart/items/" + other["id"], headers=a)).json()
    assert [line["id"] for line in remaining["items"]] == [d["id"]]


async def test_checkout_concurrency_cancel_reorder(commerce):
    c, db, _, _ = commerce
    a, b = await account(c, budget=5000), await account(c)
    d = pick(commerce)
    assert (await c.post("orders", json={}, headers=a)).status_code == 422
    assert (await c.post("orders/preview", headers=a)).status_code == 409
    assert (
        await c.post("cart/items", headers=a, json={"dish_id": d["id"]})
    ).status_code == 200

    async def preview():
        response = await c.post("orders/preview", headers=a)
        assert response.status_code == 200
        return {"confirmation_id": response.json()["confirmation_id"]}

    token = await preview()
    assert (await c.post("orders", headers=b, json=token)).status_code == 409
    assert (
        await c.patch("cart/items/" + d["id"], headers=a, json={"quantity": 2})
    ).status_code == 200
    assert (await c.post("orders", headers=a, json=token)).status_code == 409
    token = await preview()
    results = await asyncio.gather(
        *(c.post("orders", headers=a, json=token) for _ in range(2))
    )
    assert sorted(r.status_code for r in results) == [201, 409]
    order = next(r.json() for r in results if r.status_code == 201)
    assert order["total"] == 2 * d["price"]
    path = "orders/" + order["id"]
    assert not (await c.get("cart", headers=a)).json()["items"]
    assert len((await c.get("orders", headers=a)).json()["orders"]) == 1
    assert (await c.get(path, headers=b)).status_code == 404
    assert (await c.post(path + "/cancel", headers=b)).status_code == 404
    assert (await c.post(path + "/cancel", headers=a)).json()["status"] == "CANCELLED"
    assert (await c.get(path + "/track", headers=a)).json()["status"] == "CANCELLED"
    assert (await c.post(path + "/reorder", headers=a)).json()["total"] == order[
        "total"
    ]
    assert (await c.delete("cart", headers=a)).json()["items"] == []
    assert await db.orders.count_documents({"_id": order["id"]}) == 1


async def test_high_value_and_delivery(commerce):
    c, db, rs, ds = commerce
    a = await account(c, budget=50000)
    d = next(
        d
        for d in ds.values()
        if d["price"] > 100
        and rs[d["restaurant_id"]]["city"] == "Pune"
        and rs[d["restaurant_id"]]["is_open"]
    )
    assert (
        await c.post("cart/items", headers=a, json={"dish_id": d["id"], "quantity": 20})
    ).status_code == 200
    preview = (await c.post("orders/preview", headers=a)).json()
    initial = {"confirmation_id": preview["confirmation_id"]}
    second = await c.post("orders", headers=a, json=initial)
    assert second.status_code == 202 and second.json()["stage"] == "second"
    assert not (await c.get("orders", headers=a)).json()["orders"]
    assert (await c.post("orders", headers=a, json=initial)).status_code == 409
    result = await c.post(
        "orders", headers=a, json={"confirmation_id": second.json()["confirmation_id"]}
    )
    assert result.status_code == 201
    oid = result.json()["id"]
    doc = await db.orders.find_one({"_id": oid})
    for event in doc["schedule"]:
        event["at"] -= timedelta(minutes=2)
    await db.orders.update_one({"_id": oid}, {"$set": {"schedule": doc["schedule"]}})
    path = "orders/" + oid
    tracked = (await c.get(path + "/track", headers=a)).json()
    assert tracked["status"] == "DELIVERED" and len(tracked["history"]) == 5
    assert (await c.post(path + "/cancel", headers=a)).status_code == 409
    assert (await c.get("orders?section=delivered", headers=a)).json()["orders"][0][
        "id"
    ] == oid
    assert doc["created_at"] <= datetime.now(UTC)


async def test_address_changes_expiry_price_and_reorder(commerce):
    c, db, _, _ = commerce
    h = await account(c, budget=5000)
    other = await account(c)
    d = pick(commerce)
    address = {
        "label": "Work",
        "house": "1",
        "line": "Test Road",
        "locality": "Office",
        "city": "Pune",
        "postal": "411001",
    }
    created = await c.post("addresses", json=address, headers=h)
    assert created.status_code == 201
    saved = created.json()["addresses"][-1]["id"]
    path = "addresses/" + saved
    assert (await c.put(path + "/default", headers=other)).status_code == 404
    assert (await c.put(path + "/default", headers=h)).json()[
        "default_address_id"
    ] == saved
    assert (
        await c.post("cart/items", json={"dish_id": d["id"]}, headers=h)
    ).status_code == 200

    async def preview():
        p = (await c.post("orders/preview", headers=h)).json()
        return {"confirmation_id": p["confirmation_id"]}

    token = await preview()
    assert (await c.patch(path, headers=h, json={"house": "2"})).status_code == 200
    assert (await c.post("orders", headers=h, json=token)).status_code == 409
    token = await preview()
    await db.confirmations.update_many(
        {"consumed_at": None},
        {"$set": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)}},
    )
    assert (await c.post("orders", headers=h, json=token)).status_code == 409
    token = await preview()
    try:
        await db.dishes.update_one({"id": d["id"]}, {"$inc": {"price": 1}})
        assert (await c.post("orders", headers=h, json=token)).status_code == 409
    finally:
        await db.dishes.update_one({"id": d["id"]}, {"$set": {"price": d["price"]}})
    assert (await c.delete(path, headers=h)).status_code == 200
    token = await preview()
    order = (await c.post("orders", headers=h, json=token)).json()
    assert (
        await c.patch("profile/preferences", headers=h, json={"budget": 1})
    ).status_code == 200
    assert (await c.post("orders/" + order["id"] + "/reorder", headers=h)).json()[
        "code"
    ] == "BUDGET_EXCEEDED"
    assert not (await c.get("cart", headers=h)).json()["items"]


async def test_catalogue_ids_diets_and_eta(commerce):
    c, db, rs, ds = commerce
    assert set(await db.restaurants.distinct("id")) == set(rs) and len(rs) == 120
    assert set(await db.dishes.distinct("id")) == set(ds) and len(ds) == 3000
    for diet in ("jain", "eggetarian"):
        h = await account(c, diet=diet, budget=5000)
        page = (
            await c.get("dishes?min_rating=3&city=Pune&open_only=true", headers=h)
        ).json()
        assert page["dishes"]
        for item in page["dishes"]:
            assert item["restaurant"]["city"] == "Pune" and item["rating"] >= 3
            if diet == "jain":
                assert item["jain_friendly"] and item["veg_type"] == "veg"
            else:
                assert item["veg_type"] in ("egg", "veg")
        item = page["dishes"][0]
        details = (await c.get("dishes/" + item["id"], headers=h)).json()
        assert details["eta_minutes"] == item["eta_minutes"]
        matches = (await c.get("search", params={"q": item["name"]}, headers=h)).json()
        assert any(d["name"] == item["name"] for d in matches["dishes"])
        denied = next(
            d
            for d in ds.values()
            if rs[d["restaurant_id"]]["is_open"]
            and (
                d["veg_type"] == "nonveg"
                if diet == "eggetarian"
                else d["veg_type"] == "veg" and not d["jain_friendly"]
            )
        )
        assert (
            await c.post("cart/items", headers=h, json={"dish_id": denied["id"]})
        ).json()["code"] == "DIET_VIOLATION"


async def test_rollback_after_cart_clear(commerce, monkeypatch):
    from pymongo.asynchronous.collection import AsyncCollection
    from pymongo.errors import OperationFailure

    c, db, _, _ = commerce
    h = await account(c, budget=5000)
    d = pick(commerce)
    await c.post("cart/items", headers=h, json={"dish_id": d["id"]})
    token = {
        "confirmation_id": (await c.post("orders/preview", headers=h)).json()[
            "confirmation_id"
        ]
    }
    original = AsyncCollection.insert_one

    async def fail_order(collection, *args, **kwargs):
        if collection.database.name == db.name and collection.name == "orders":
            raise OperationFailure("isolated rollback check")
        return await original(collection, *args, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(AsyncCollection, "insert_one", fail_order)
        assert (await c.post("orders", headers=h, json=token)).status_code == 503
    assert (await c.get("cart", headers=h)).json()["items"]
    assert not (await c.get("orders", headers=h)).json()["orders"]
    assert (await c.post("orders", headers=h, json=token)).status_code == 201
