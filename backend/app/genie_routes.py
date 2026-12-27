"""Authenticated web transport for the same agent used by the terminal."""

import asyncio
import json
import logging
from contextlib import suppress
from time import monotonic
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field

from agent.agent import GenieAgent
from agent.llm import create_llm
from agent.mcp_client import connect_mcp
from agent.memory import ConversationStore
from agent.ordering import Pending

from .auth_routes import bearer, current_customer

Customer = Annotated[dict, Depends(current_customer)]
Credentials = Annotated[HTTPAuthorizationCredentials, Depends(bearer)]
ChatId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
log = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)
    chat_id: ChatId | None = None
    reply_to: str | None = Field(None, pattern=r"^[a-f0-9]{24}$")


class ChatRuntime:
    """One-shot approvals never go into chat history or the browser."""

    def __init__(self):
        self.pending: dict[tuple[str, str], tuple[float, str, Pending]] = {}
        self.active: set[tuple[str, str]] = set()
        self.model_factory = create_llm

    def consume(self, key, reply_to):
        now = monotonic()
        for old in [k for k, v in self.pending.items() if v[0] <= now]:
            self.pending.pop(old)
        entry = self.pending.pop(key, None)
        return entry[2] if entry and entry[1] == reply_to else None


def store_for(request, customer):
    return ConversationStore(request.app.state.db, str(customer["_id"]))


async def conversations(request: Request, customer: Customer):
    return [
        {"id": row["_id"], "text": row["text"][:80], "at": row["at"]}
        for row in await store_for(request, customer).recent()
    ]


async def history(chat_id: ChatId, request: Request, customer: Customer):
    store = store_for(request, customer)
    store.chat_id = chat_id
    rows = await store.history()
    if not rows:
        raise HTTPException(404, "Conversation not found.")
    return [
        {
            "id": str(row["_id"]),
            "user": row["user"],
            "reply": row["reply"],
            "tools": row["tools"],
            "at": row["at"],
        }
        for row in rows
    ]


async def delete(chat_id: ChatId, request: Request, customer: Customer):
    store = store_for(request, customer)
    store.chat_id = chat_id
    runtime = request.app.state.genie
    key = (str(store.owner), chat_id)
    if key in runtime.active:
        raise HTTPException(409, "Wait for the current message to finish.")
    runtime.pending.pop(key, None)
    await store.clear()
    return Response(status_code=204)


def internal_mcp(request, credentials):
    # Use the actual authenticated Streamable HTTP route without forwarding to
    # any user-controlled hostname or requiring an extra public network hop.
    return connect_mcp(
        credentials.credentials,
        backend_url="http://127.0.0.1:8000",
        transport=httpx.ASGITransport(app=request.app),
    )


def event(kind, **payload):
    return "data: " + json.dumps({"type": kind, **payload}, ensure_ascii=False) + "\n\n"


def stream(iterator):
    return StreamingResponse(
        iterator,
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


def order_card(data):
    return {
        k: data[k]
        for k in ("id", "restaurant", "status", "total", "can_cancel", "eta_minutes")
    }


async def order_events(
    order_id: ChatId, request: Request, customer: Customer, credentials: Credentials
):
    async def updates():
        async with internal_mcp(request, credentials) as client:
            previous = None
            for _ in range(120):
                order = await client.invoke("track_order", {"order_id": order_id})
                if "code" in order:
                    yield event("error", message="Order unavailable.")
                    return
                if order["status"] != previous:
                    previous = order["status"]
                    yield event("order", order=order_card(order))
                if previous in {"DELIVERED", "CANCELLED"}:
                    return
                await asyncio.sleep(3)

    return stream(updates())


async def chat(
    body: ChatRequest, request: Request, customer: Customer, credentials: Credentials
):
    runtime: ChatRuntime = request.app.state.genie
    memory = store_for(request, customer)
    if body.chat_id:
        memory.chat_id = body.chat_id
        if not await memory.history(1):
            raise HTTPException(404, "Conversation not found.")
    key = (str(memory.owner), memory.chat_id)
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def emit(kind, **payload):
        queue.put_nowait(event(kind, **payload))

    def completed(name, data):
        emit("tool_end", name=name, ok=bool(data) and "code" not in data)
        if name in {"add_to_cart", "place_order"}:
            emit("cart")
        if name in {"track_order", "place_order", "cancel_order"} and data.get("id"):
            emit("order", order=order_card(data))
        if name in {"search_restaurants", "get_menu"} and not data.get("saved_items"):
            dishes = []
            saved = set(data.get("saved_dish_ids", []))
            for d in data.get("dishes", []):
                if (
                    d["blocked_reason"]
                    or not d["restaurant"]["is_open"]
                    or (saved and d["id"] not in saved)
                ):
                    continue
                dishes.append(
                    {
                        "id": d["id"],
                        "name": d["name"],
                        "price": d["price"],
                        "restaurant": d["restaurant"]["name"],
                        "restaurant_id": d["restaurant_id"],
                        "city": d["restaurant"]["city"],
                        "eta": d["eta_minutes"],
                        "diet": d["veg_type"],
                    }
                )
            if dishes:
                emit("dishes", dishes=dishes[:3])

    async def run():
        streamed = False

        def delta(text):
            nonlocal streamed
            streamed = True
            emit("delta", text=text)

        try:
            async with internal_mcp(request, credentials) as client:
                agent = GenieAgent(client, runtime.model_factory(), memory)
                if body.chat_id:
                    await agent.resume(body.chat_id)
                agent.ordering.pending = runtime.consume(key, body.reply_to)
                client.on_result = completed
                agent.on_delta = delta
                reply = await agent.ask(
                    body.message, trace=lambda name: emit("tool_start", name=name)
                )
                if not streamed:
                    for line in reply.splitlines(keepends=True):
                        emit("delta", text=line)
                pending = agent.ordering.pending
                if pending and memory.last_turn:
                    runtime.pending[key] = (
                        monotonic() + 300,
                        memory.last_turn,
                        pending,
                    )
                    emit("approval", kind_name=pending.kind)
                emit(
                    "done",
                    chat_id=memory.chat_id,
                    turn_id=memory.last_turn,
                    reply=reply,
                )
        except Exception as exc:  # noqa: BLE001 - sanitize faults after SSE headers are sent
            log.warning("Genie turn failed (%s)", type(exc).__name__)
            emit(
                "error",
                message="Genie couldn't finish. Check your cart and orders before retrying.",
            )
        finally:
            queue.put_nowait(None)

    async def events():
        if key in runtime.active:
            yield event(
                "error",
                message="This conversation is busy. Wait for the current reply.",
            )
            return
        runtime.active.add(key)
        worker = asyncio.create_task(run())
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
            runtime.active.discard(key)

    return stream(events())
