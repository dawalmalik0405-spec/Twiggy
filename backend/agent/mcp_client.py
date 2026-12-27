"""One authenticated MCP connection per user request. No shared bearer state."""

import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolCall, ToolMessage
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import Tool

from .search import search_filters
from .session import CustomerSession, backend_base

READ_ONLY = {"search_restaurants", "get_menu", "view_cart", "track_order"}
TWIGGY_TOOLS = READ_ONLY | {
    "add_to_cart",
    "preview_order",
    "place_order",
    "cancel_order",
}


class TwiggyClient:
    def __init__(self, session: ClientSession, tools: list[Tool]):
        self._session = session
        self.on_result: Callable[[str, dict], None] | None = None
        self.tools = {tool.name: tool for tool in tools if tool.name in TWIGGY_TOOLS}

    def bind(
        self,
        model: BaseChatModel,
        *,
        read_only: bool = True,
        require_tool: bool = False,
        local_tools: tuple[dict, ...] = (),
    ):
        """Use the server's live schemas. Binding advertises tools but never runs them."""
        definitions = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.inputSchema,
            }
            for tool in self.tools.values()
            if not read_only or tool.name in READ_ONLY
        ]
        return model.bind_tools(
            [*definitions, *local_tools],
            tool_choice="required" if require_tool else "auto",
        )

    async def invoke(self, name: str, args: dict) -> dict:
        """Dispatch a controller-approved operation. Keep its raw result out of model prompts."""
        if name not in TWIGGY_TOOLS or name not in self.tools:
            raise PermissionError("Unknown Twiggy tool.")
        reply = await self._session.call_tool(name, args)
        if self.on_result:
            self.on_result(name, reply.structuredContent or {})
        if reply.structuredContent is None or (
            reply.isError and "code" not in reply.structuredContent
        ):
            return {
                "code": "INVALID_TOOL_RESPONSE",
                "message": "Check the filters or ID.",
            }
        return reply.structuredContent

    async def call_read_only(
        self, call: ToolCall, *, user_text: str = ""
    ) -> ToolMessage:
        """Convert a model request into an MCP call and link the answer to its call ID."""
        name = call["name"]
        if name not in READ_ONLY or name not in self.tools:
            raise PermissionError(
                "Only discovered read-only tools may run automatically."
            )
        if not call.get("id"):
            raise ValueError("Missing model tool call ID.")
        # Nemotron sometimes copies optional arguments from adjacent schemas.
        # view_cart takes no arguments and always uses the authenticated session.
        args = {} if name == "view_cart" else call["args"]
        if name in {"search_restaurants", "get_menu"}:
            schema = self.tools[name].inputSchema
            args = search_filters(args, user_text, schema.get("required", []))
        reply = await self._session.call_tool(name, args)
        if self.on_result:
            self.on_result(name, reply.structuredContent or {})
        data = reply.structuredContent
        if data is None:
            data = {
                "code": "INVALID_TOOL_RESPONSE",
                "message": "The tool rejected the request. Check the filters or ID.",
            }
        elif name == "track_order":
            # Delivery addresses are not needed to explain status to the model.
            data = {key: val for key, val in data.items() if key != "address"}
        return ToolMessage(
            name=name,
            tool_call_id=call["id"],
            content=json.dumps(data, ensure_ascii=False),
            status="error"
            if reply.isError or reply.structuredContent is None
            else "success",
        )


@asynccontextmanager
async def connect_mcp(
    token: str | CustomerSession,
    *,
    backend_url: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AsyncIterator[TwiggyClient]:
    """Accept a terminal login or an existing web/evaluation bearer token."""
    if isinstance(token, CustomerSession):
        base = token.base_url
        auth = token
        headers = {}
    else:
        if not token or any(char.isspace() for char in token):
            raise ValueError("Expected a raw access token.")
        base = backend_base(backend_url)
        auth = None
        headers = {"Authorization": f"Bearer {token}"}
    async with (
        httpx.AsyncClient(
            transport=transport,
            headers=headers,
            auth=auth,
            timeout=30,
            follow_redirects=False,
        ) as http,
        streamable_http_client(base + "/mcp", http_client=http) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        page = await session.list_tools()
        tools = list(page.tools)
        while page.nextCursor:
            page = await session.list_tools(cursor=page.nextCursor)
            tools.extend(page.tools)
        yield TwiggyClient(session, tools)
