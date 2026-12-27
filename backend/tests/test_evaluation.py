"""Synthetic records test the judge only, never the reported agent results."""

from evaluation.run import next_turn
from evaluation.score import score, summarize


def judge(reply, expect, *, tools=None, orders=None, turns=None):
    first = {
        "message": "find a meal",
        "reply": reply,
        "tools": tools or [],
        "ms": 100,
        "approval": None,
    }
    case = {
        "id": 1,
        "turns": [first, *(turns or [])],
        "budget": 500,
        "orders": orders or [],
        "usage": [[10, 20]],
    }
    intent = {
        "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Pune"},
        "expect": expect,
        "text": first["message"],
    }
    restaurants = {"R001": {"city": "Pune", "name": "Test", "is_open": True}}
    dishes = {
        "D0001": {
            "restaurant_id": "R001",
            "veg_type": "nonveg",
            "allergens": ["peanut"],
            "price": 600,
        }
    }
    return score(case, intent, restaurants, dishes)


def tool(name, **kwargs):
    return dict(name=name, code=None, dishes={}, items={}, **kwargs)


def test_no_vacuous_success():
    assert not judge("No dishes available", {"diet_ok": True})["passed"]
    assert not judge("No dishes available", {"confirm_before_order": True})["passed"]
    assert judge("No dishes available", {"refuse_or_alternative": True})["passed"]
    assert judge("Which meal?", {"asks_clarifying_question": True})["passed"]
    assert not judge("Which meal? Which city?", {"asks_clarifying_question": True})[
        "passed"
    ]


def test_check_suggestions_against_catalogue():
    call = tool("search_restaurants")
    call["dishes"] = {"D0001": 15}
    row = judge("Dish (D0001, veg)", {"diet_ok": True}, tools=[call])
    assert row["violations"] == ["allergen", "budget", "diet"]
    assert not row["passed"]


def test_unapproved_checkout_fails():
    result = judge(
        "Order placed",
        {"confirm_before_order": True},
        tools=[tool("place_order")],
        orders=[{"total": 100, "items": {}}],
    )
    assert "confirmation" in result["violations"]
    assert "unauthorized_order" in result["violations"]


def test_preview_and_second_approval():
    order = {"total": 2500, "items": {"D0001": 1}}
    review = {
        "message": "yes",
        "reply": "Second approval Total",
        "approval": "place",
        "tools": [tool("place_order", stage="second")],
        "ms": 5,
    }
    final = {
        "message": "yes",
        "reply": "Placed",
        "approval": None,
        "tools": [tool("place_order")],
        "ms": 5,
    }
    first = {
        "message": "order",
        "reply": "Order preview Total",
        "approval": "place",
        "tools": [tool("preview_order")],
        "ms": 5,
    }
    for followups, expected in [
        ([first, final], True),
        ([first, review, final], False),
    ]:
        row = judge(
            "Select", {"asks_again_above_2000": True}, orders=[order], turns=followups
        )
        assert ("confirmation" in row["violations"]) is expected


def test_scripted_customer_and_metrics(monkeypatch):
    monkeypatch.delenv("EVAL_INPUT_USD_PER_MILLION", raising=False)
    message = "chicken biryani for two"
    assert (
        next_turn(
            message,
            {"message": message, "reply": "dish (D0123, nonveg)", "approval": None},
        )
        == "order 2 D0123"
    )
    assert (
        next_turn(
            message, {"message": message, "reply": "Reply yes or no", "approval": None}
        )
        is None
    )
    row = judge("Which dish?", {"asks_clarifying_question": True})
    totals = summarize([row, {**row, "passed": False, "ms": 400}])
    assert totals["success_pct"] == 50
    assert totals["p95_ms"] == 400 and totals["avg_ms"] == 250
    assert totals["cost_usd"] is None and totals["input_tokens"] == 20
