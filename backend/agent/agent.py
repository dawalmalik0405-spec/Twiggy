"""Run from backend with python -m agent.agent."""

import asyncio
import getpass
import json
import re
import sys
from collections import deque
from collections.abc import Callable

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pymongo.errors import PyMongoError

from app.config import DatabaseSettings
from app.database import connect

from .hinglish import localize, translate
from .llm import create_llm
from .mcp_client import READ_ONLY, TwiggyClient, connect_mcp
from .meals import VAGUE, normalized
from .memory import ConversationStore
from .ordering import Ordering, Pending
from .prompts import ANSWER_PROMPT, CONVERSATION_TOOL, SYSTEM_PROMPT
from .search import direct_search, food_results
from .session import CustomerSession

WRITE_HELP = "Please specify the action, for example ‘add D0001’, ‘preview order’ or ‘cancel my order’."


class GenieAgent:
    """One instance per authenticated conversation, inside its MCP session."""

    def __init__(
        self,
        client: TwiggyClient,
        model: BaseChatModel,
        memory: ConversationStore | None = None,
    ):
        self.client = client
        self.memory = memory
        self.ordering = Ordering(client)
        self.lock = asyncio.Lock()
        self.model = model
        self.on_delta: Callable[[str], None] | None = None
        self.planner = client.bind(
            model, require_tool=True, local_tools=(CONVERSATION_TOOL,)
        )
        self.history: deque[BaseMessage] = deque(maxlen=12)

    async def resume(self, chat_id: str | None = None) -> None:
        if self.memory is None:
            raise RuntimeError("Conversation storage is unavailable.")
        rows = await self.memory.open(chat_id)
        self.reset()
        for row in rows:
            self.history.extend(
                [HumanMessage(content=row["user"]), AIMessage(content=row["reply"])]
            )
        if rows:
            self.ordering.context = rows[-1]["context"]

    def reset(self) -> None:
        self.history.clear()
        self.ordering = Ordering(self.client)

    async def ask(
        self, text: str, *, trace: Callable[[str], None] | None = None
    ) -> str:
        """Serialize approvals and store only public messages and reference IDs."""
        async with self.lock:
            if len(text) > 4000 or re.search(
                r"(?i)(?:nvapi-|bearer\s+\S+|eyJ[\w-]+\.[\w-]+\.)", text
            ):
                self.ordering.pending = None
                return "Send a shorter message without API keys or access tokens."
            tools = []

            def record(name: str):
                if len(tools) >= 8:
                    raise RuntimeError("Tool call limit reached.")
                tools.append(name)
                if trace:
                    trace(name)

            try:
                async with asyncio.timeout(90):
                    pending = self.ordering.pending
                    request, hindi = translate(text, pending.kind if pending else None)
                    if hindi:
                        self.ordering.context["hinglish"] = True
                    use_hinglish = self.ordering.context.get("hinglish", False)
                    reply = await self.ordering.handle(request, record)
                    if reply is None:
                        reply = await self.lookup(request, record)
                    if use_hinglish:
                        self.ordering.context["hinglish"] = True
                        reply = localize(reply)
            except TimeoutError:
                self.ordering.pending = None
                reply = (
                    "The request timed out. Check your cart and orders before retrying."
                )
            public = reply
            if self.ordering.address:
                public = public.replace(self.ordering.address, "[saved address]")
            self.history.extend([HumanMessage(content=text), AIMessage(content=public)])
            if self.memory:
                try:
                    await self.memory.save(text, public, self.ordering.context, tools)
                except PyMongoError:
                    reply += "\nThis turn couldn't be saved. Don't repeat a purchase to save it."
            return reply

    async def lookup(self, text: str, trace: Callable[[str], None]) -> str:
        user = HumanMessage(content=text.strip())
        messages = [SystemMessage(content=SYSTEM_PROMPT), *self.history, user]
        direct = direct_search(text)
        decision = direct or await self.planner.ainvoke(messages)
        if len(decision.tool_calls) != 1 or decision.invalid_tool_calls:
            return (
                "I couldn't select one action. Could you ask for one thing at a time?"
            )
        call = decision.tool_calls[0]
        name = call["name"]
        if (
            not self.history
            and VAGUE.fullmatch(normalized(text))
            and name != "conversation"
        ):
            return "What kind of food are you in the mood for?"
        if name == "conversation":
            reply = conversation_reply(call["args"])
        elif name not in READ_ONLY or name not in self.client.tools:
            reply = WRITE_HELP
        else:
            browse_only = False
            if name in {"search_restaurants", "get_menu"}:
                limits = self.ordering.food_limits()
                args = call["args"]
                if "allergens" in limits:
                    extra = args.get("allergens")
                    args["allergens"] = sorted(
                        set(limits["allergens"]).union(
                            extra if isinstance(extra, list) else []
                        )
                    )
                if "diet" in limits:
                    # Explicit browsing can switch categories, but cannot reset the cart's diet.
                    browse_only = bool(
                        direct
                        and args.get("diet") == "nonveg"
                        and re.match(r"^(?:show|find|list|search)\b", normalized(text))
                    )
                    if (
                        not browse_only
                        and re.search(
                            r"\bnon[ -]?veg(?:etarian)?\b", text, re.IGNORECASE
                        )
                        and not re.search(
                            r"\b(?:no|without|avoid|exclude)\s+non", text, re.IGNORECASE
                        )
                    ):
                        return "That conflicts with the diet in this chat. Would you like a compatible alternative?"
                    if not browse_only:
                        args["diet"] = limits["diet"]
            if (
                name in {"search_restaurants", "get_menu"}
                and "max_total" in self.ordering.context
            ):
                args = call["args"]
                cap = self.ordering.context["max_total"]
                price = args.get("max_price")
                args["max_price"] = min(price, cap) if type(price) is int else cap
            # MCP spice_level is exact. Only a generic spicy request permits a
            # retry at another spicy level. All other limits remain unchanged.
            levels = (
                (4, 3, 5)
                if direct and call["args"].get("spice_level") == 4
                else (None,)
            )
            for level in levels:
                if level is not None:
                    call["args"]["spice_level"] = level
                if trace:
                    trace(name)
                result = await self.client.call_read_only(call, user_text=text)
                data = json.loads(result.content)
                if result.status == "error":
                    return f"{name} ({data['code']}): {data['message']}"
                if data.get("dish_total"):
                    break
            if name == "search_restaurants":
                if (
                    direct
                    and data.get("favourites_only")
                    and data.get("saved_items") is None
                ):
                    # For unfiltered saved lists, search ranks direct saves first.
                    # Stop once both the restaurant list and saved dishes are exhausted.
                    size = data["page_size"]
                    page = data
                    while page["page"] * size < page["total"] or (
                        len(page["saved_dish_ids"]) == size
                        and page["page"] * size < page["dish_total"]
                    ):
                        args = {**call["args"], "page": page["page"] + 1}
                        if trace:
                            trace(name)
                        extra = await self.client.call_read_only(
                            {**call, "args": args}, user_text=text
                        )
                        if extra.status == "error":
                            return "I couldn't load the complete favourites list. Please try again."
                        page = json.loads(extra.content)
                        for field in (
                            "dishes",
                            "restaurants",
                            "saved_dish_ids",
                            "saved_restaurant_ids",
                        ):
                            data[field].extend(page[field])
                reply = food_results(data)
                period = call["args"].get("meal_period")
                if (
                    period
                    and data["dishes"]
                    and call["args"].get("sort", "recommended") == "recommended"
                ):
                    reply = f"Picks for {period} · IST\n" + reply
                if browse_only:
                    reply += "\nYour chat diet still applies to the cart. Start a new chat to change it."
                if (
                    direct
                    and re.search(r"\blight\b", text, re.IGNORECASE)
                    and data["dishes"]
                ):
                    reply += "\nCalorie information isn't available, so I can't verify how light these dishes are."
                rows = (data.get("saved_items") or data)["dishes"]
                selected = [
                    d["id"]
                    for d in rows
                    if f"({d['id']}," in reply and not d["blocked_reason"]
                ]
                self.ordering.context["options"] = selected
                if selected and re.match(
                    r"^(?:please )?(?:order|add)\b", text.strip(), re.IGNORECASE
                ):
                    if len(selected) == 1:
                        self.ordering.pending = Pending(
                            "select",
                            {"dish_id": selected[0]},
                            checkout=text.lower()
                            .removeprefix("please ")
                            .startswith("order"),
                        )
                        reply += "\nNo order was placed. Add this dish to your cart? Reply yes or no."
                    else:
                        reply += "\nWhich one would you like? Say ‘add the second one’ or use a dish ID."
            elif name == "get_menu":
                dishes = [d for d in data["dishes"] if not d["blocked_reason"]]
                self.ordering.context["options"] = [d["id"] for d in dishes]
                reply = (
                    "\n".join(
                        f"{n}. {d['name']} ({d['id']}) — ₹{d['price']} · spice {d['spice_level']}/5"
                        for n, d in enumerate(dishes, 1)
                    )
                    or "No eligible dishes on this menu."
                )
            else:
                if name == "track_order":
                    self.ordering.context["order_id"] = data["id"]
                reply = await self.summarize(user, decision, result)
        return reply

    async def summarize(
        self, user: HumanMessage, decision: AIMessage, result: BaseMessage
    ) -> str:
        messages = [
            SystemMessage(content=ANSWER_PROMPT),
            *self.history,
            user,
            decision,
            result,
        ]
        if self.on_delta:
            parts = []
            async for chunk in self.model.astream(messages):
                if chunk.text:
                    parts.append(chunk.text)
                    self.on_delta(chunk.text)
            return "".join(parts).strip() or "I couldn't summarize this lookup."
        final = await self.model.ainvoke(messages)
        return (
            final.text.strip() or "I couldn't summarize the result. Please try again."
        )


def conversation_reply(args: dict) -> str:
    if args.get("reason") == "write":
        return WRITE_HELP
    if args.get("reason") == "greeting":
        return "Hi, I'm Genie. What would you like to find?"
    question = str(args.get("question") or "").split("?")[0].strip()
    return f"{question}?" if question else "What dish or cuisine would you like?"


async def main() -> None:
    model = create_llm()
    async with CustomerSession() as session:
        print(f"Sign in to Twiggy at {session.base_url}")
        for _ in range(3):
            email = input("Twiggy email: ").strip()
            try:
                await session.login(email, getpass.getpass("Password (hidden): "))
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in {401, 422}:
                    raise
                print("Check your email and password.")
            else:
                await chat(session, model)
                return
        print("Sign-in failed. Restart Genie to try again.")


async def chat(session: CustomerSession, model: BaseChatModel) -> None:
    async with connect_mcp(session) as client, connect(DatabaseSettings()) as db:
        memory = ConversationStore(db, session.user_id)
        genie = GenieAgent(client, model, memory)
        await genie.resume()
        print("Connected:", ", ".join(sorted(client.tools)))
        print("Chat", memory.chat_id, "· /history /chats /resume ID /new /clear /exit")
        if genie.history:
            print(
                "Resumed your last conversation. Ask for a fresh preview before ordering."
            )
        while True:
            try:
                text = await asyncio.to_thread(input, "You: ")
            except EOFError:
                return
            text = text.strip()
            if text.lower() in {"/exit", "exit", "quit"}:
                return
            if text == "/history":
                for row in await memory.history():
                    print("You:", row["user"], "\nGenie:", row["reply"])
            elif text == "/chats":
                for row in await memory.recent():
                    print(row["_id"], row["at"], row["text"][:60])
            elif text.startswith("/resume "):
                try:
                    await genie.resume(text.split(maxsplit=1)[1])
                    print("Resumed", memory.chat_id)
                except LookupError:
                    print("Conversation not found.")
            elif text in {"/clear", "/new"}:
                if text == "/clear":
                    await memory.clear()
                else:
                    memory.new()
                genie.reset()
                print("New chat", memory.chat_id)
            elif text:
                reply = await genie.ask(text, trace=lambda name: print(f"[MCP] {name}"))
                print("Genie:", reply)


if __name__ == "__main__":
    try:
        # The socket-only CLI can use SelectorEventLoop on Windows, avoiding
        # Proactor's connection_lost callback when a peer resets a closing socket.
        with asyncio.Runner(
            loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None
        ) as runner:
            runner.run(main())
    except KeyboardInterrupt:
        pass
    except (
        ExceptionGroup,
        RuntimeError,
        ValueError,
        OSError,
        httpx.HTTPError,
        EOFError,
    ) as exc:
        # Avoid dumping model requests, credentials or full tool results in the terminal.
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        if getattr(getattr(exc, "response", None), "status_code", None) == 401:
            sys.exit(
                "Authentication expired or was revoked. Restart Genie to sign in again."
            )
        sys.exit(
            f"Genie stopped ({type(exc).__name__}). Check BACKEND_URL, FastAPI and NVIDIA_API_KEY."
        )
