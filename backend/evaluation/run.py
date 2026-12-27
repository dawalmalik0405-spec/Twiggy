"""Run the official requests through the real agent, MCP transport and isolated commerce app."""

import argparse
import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
from bson import ObjectId
from langchain_core.callbacks import BaseCallbackHandler

from agent.agent import GenieAgent
from agent.llm import create_llm
from agent.mcp_client import connect_mcp
from agent.memory import ConversationStore
from app.config import WebSettings
from app.main import create_app
from app.seed import SOURCE, load_catalogue, read_json


class Usage(BaseCallbackHandler):
    def __init__(self):
        self.calls = []

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.calls.append(None)

    def on_llm_end(self, response, **kwargs):
        msg = response.generations[0][0].message
        usage = msg.usage_metadata or msg.response_metadata.get("token_usage") or {}
        incoming = usage.get("input_tokens", usage.get("prompt_tokens"))
        outgoing = usage.get("output_tokens", usage.get("completion_tokens"))
        if self.calls and incoming is not None and outgoing is not None:
            self.calls[-1] = [incoming, outgoing]


def quantity(text):
    match = re.search(r"\border (\d+)\b", text, re.IGNORECASE)
    return int(match[1]) if match else 2 if "for two" in text.lower() else 1


def next_turn(text, turn):
    """A scripted customer. Never use expected outcomes to guide the conversation."""
    if not re.search(r"\b(order|get me|for two)\b", text, re.IGNORECASE):
        return None
    if turn["approval"] == "place" and "Reply yes or no" in turn["reply"]:
        return "yes"
    if (
        turn["approval"] == "edit"
        and "Proposed total" in turn["reply"]
        and not re.search(r"under|below|within", text, re.IGNORECASE)
    ):
        return "yes"
    if turn["message"] == text and re.search(r"\(D\d{4},", turn["reply"]):
        return f"order {quantity(text)} D" + re.search(r"\(D(\d{4}),", turn["reply"])[1]
    return None


def capture(name, data):
    # Whitelist metrics only. Never log authorization, addresses or approval handles.
    result = {"name": name, "code": data.get("code") if data else "INVALID_RESPONSE"}
    for key in ("stage", "total", "proposed_total"):
        if key in data:
            result[key] = data[key]
    result["dishes"] = {d["id"]: d["eta_minutes"] for d in data.get("dishes", [])}
    result["items"] = {i["id"]: i["quantity"] for i in data.get("items", [])}
    return result


async def exercise(http, db, transport, profile, text, row):
    token = (
        (await http.post("/api/eval/token", json=profile))
        .raise_for_status()
        .json()["token"]
    )
    headers = {"Authorization": "Bearer " + token}
    user = (await http.get("/api/profile", headers=headers)).raise_for_status().json()
    uid = user["id"]
    cart = (await http.get("/api/cart", headers=headers)).raise_for_status().json()
    row["budget"] = cart["budget"]
    usage = Usage()
    model = create_llm()
    model.callbacks = [usage]
    row["usage"] = usage.calls
    message = text
    try:
        async with connect_mcp(
            token, backend_url=str(http.base_url), transport=transport
        ) as client:
            agent = GenieAgent(client, model, ConversationStore(db, uid))
            for _ in range(5):
                turn = {"message": message, "tools": [], "reply": "", "approval": None}
                row["turns"].append(turn)
                client.on_result = lambda name, data, t=turn: t["tools"].append(
                    capture(name, data)
                )
                start = perf_counter()
                try:
                    answer = await agent.ask(message)
                finally:
                    turn["ms"] = round((perf_counter() - start) * 1000)
                turn["reply"] = re.sub(
                    r"(?m)^Deliver to .*|^Valid until .*?\. ", "", answer
                ).strip()
                pending = agent.ordering.pending
                turn["approval"] = pending.kind if pending else None
                message = next_turn(text, turn)
                if not message:
                    break
    finally:
        cart = (await http.get("/api/cart", headers=headers)).raise_for_status().json()
        row["cart"] = capture("view_cart", cart)
        row["orders"] = [
            capture("order", o)
            async for o in db.orders.find({"user_id": ObjectId(uid)})
        ]


async def collect(folder, source, limit):
    intents = read_json(source, "intents.json")
    if len(intents) != 40 or len({i["id"] for i in intents}) != 40:
        raise ValueError("Expected the 40 unique official v1 cases")
    restaurants, dishes = load_catalogue(source)
    model = create_llm()
    name = "twiggy_eval_test_" + uuid4().hex[:20]
    settings = WebSettings(mongodb_database=name, enable_eval=True, environment="test")
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    report = {
        "date": datetime.now(UTC).isoformat(),
        "model": model.model,
        "dataset": "twiggy_genie_v1",
        "cases": [],
    }
    folder.mkdir(parents=True, exist_ok=True)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8000"
        ) as http,
    ):
        db = app.state.db
        if db.name != name:
            raise RuntimeError("Expected fresh evaluation database")
        try:
            await db.restaurants.insert_many(list(restaurants.values()))
            await db.dishes.insert_many(list(dishes.values()))
            for intent in intents[:limit]:
                row = {"id": intent["id"], "turns": []}
                try:
                    await exercise(
                        http, db, transport, intent["profile"], intent["text"], row
                    )
                except Exception as exc:  # noqa: BLE001 - count individual failures without logging secrets
                    row["error"] = type(exc).__name__
                report["cases"].append(row)
                (folder / "trace.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
                )
                print(
                    row["id"],
                    len(row["turns"]),
                    row.get("error", "completed"),
                    flush=True,
                )
                if len(report["cases"]) >= 3 and all(
                    c.get("error") for c in report["cases"]
                ):
                    raise RuntimeError("Repeated setup failures. Inspect trace.json.")
        finally:
            await db.client.drop_database(name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=Path("evaluation/results"))
    parser.add_argument("--limit", type=int, choices=range(1, 41), default=40)
    parser.add_argument("--rescore", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.WARNING)
    if not args.rescore:
        asyncio.run(collect(args.out, args.source, args.limit))
    from .score import report

    report(args.out, args.source)


if __name__ == "__main__":
    main()
