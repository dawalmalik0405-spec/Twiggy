"""Discover public OAuth clients without trusting arbitrary callback URLs."""

import asyncio
import json
import re
import socket
from collections import OrderedDict
from ipaddress import ip_address
from time import monotonic
from urllib.parse import urlsplit

import aiohttp
from mcp.shared.auth import OAuthClientInformationFull
from pydantic import AnyHttpUrl
from yarl import URL

SCOPES = ["twiggy", "offline_access"]
MAX_DOCUMENT = 65536


def web_location(value: str, *, desktop=False) -> bool:
    """Require a canonical HTTPS domain or an explicit native loopback port."""
    try:
        if not isinstance(value, str) or len(value) > 2048 or not value.isascii():
            return False
        url = urlsplit(value)
        if (
            not url.netloc
            or url.username is not None
            or "?" in value
            or "#" in value
            or "\\" in value
            or "*" in value
            or str(AnyHttpUrl(value)) != value
            or re.search(r"[\x00-\x20\x7f]", value)
        ):
            return False
        if desktop and url.scheme == "http":
            return url.hostname in {"127.0.0.1", "::1", "localhost"} and bool(
                url.port and url.port >= 1024
            )
        host = url.hostname or ""
        return (
            url.scheme == "https"
            and url.port is None
            and "." in host
            and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", host) is not None
            and not host.endswith((".localhost", ".local", ".internal", ".home.arpa"))
        )
    except ValueError:
        return False


def public_socket(address):
    # Validate the actual numeric connection target after DNS resolution.
    family, kind, protocol, _, endpoint = address
    ip = ip_address(endpoint[0])
    if (
        family != socket.AF_INET
        or not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or endpoint[1] != 443
    ):
        raise OSError("Metadata must use a public HTTPS address")
    return socket.socket(family, kind, protocol)


async def fetch_document(client_id: str) -> tuple[dict, int]:
    connector = aiohttp.TCPConnector(
        family=socket.AF_INET, socket_factory=public_socket
    )
    async with (
        aiohttp.ClientSession(
            connector=connector,
            timeout=aiohttp.ClientTimeout(total=5),
            auto_decompress=False,
            trust_env=False,
            headers={"Accept-Encoding": "identity"},
        ) as http,
        http.get(URL(client_id, encoded=True), allow_redirects=False) as response,
    ):
        if response.status != 200 or response.content_type != "application/json":
            raise ValueError("Expected OAuth metadata JSON")
        body = bytearray()
        async for chunk in response.content.iter_chunked(8192):
            body.extend(chunk)
            if len(body) > MAX_DOCUMENT:
                raise ValueError("Oversized client metadata")
        control = response.headers.get("Cache-Control", "").lower()
        age = re.search(r"(?:^|,\s*)max-age=(\d+)", control)
        ttl = min(int(age[1]), 300) if age else 0
        if "no-store" in control or "no-cache" in control:
            ttl = 0
        return json.loads(body), ttl


def parse_client(client_id: str, document: dict, allowed: set[str]):
    if not isinstance(document, dict) or document.get("client_id") != client_id:
        return None
    name = document.get("client_name")
    redirects = document.get("redirect_uris")
    methods = document.get(
        "token_endpoint_auth_methods_supported",
        [document.get("token_endpoint_auth_method", "none")],
    )
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 128
        or not isinstance(redirects, list)
        or not 1 <= len(redirects) <= 16
        or not isinstance(methods, list)
        or "none" not in methods
        or "authorization_code"
        not in document.get("grant_types", ["authorization_code"])
        or "code" not in document.get("response_types", ["code"])
    ):
        return None
    # Only trust same-origin redirects published by this client. Cross-origin
    # destinations require explicit operator approval.
    callbacks = [
        uri
        for uri in redirects
        if isinstance(uri, str)
        and (
            uri in allowed
            or (
                web_location(uri) and urlsplit(uri).netloc == urlsplit(client_id).netloc
            )
        )
    ]
    if not callbacks:
        return None
    return OAuthClientInformationFull(
        client_id=client_id,
        client_name=name,
        redirect_uris=callbacks,
        token_endpoint_auth_method="none",
        scope=" ".join(SCOPES),
        grant_types=[
            g
            for g in ("authorization_code", "refresh_token")
            if g in document.get("grant_types", ["authorization_code", "refresh_token"])
        ],
    )


class MetadataClients:
    def __init__(self, allowed: set[str]):
        self.allowed = allowed
        self.cache = OrderedDict()
        self.slots = asyncio.Semaphore(6)

    async def resolve(self, client_id: str):
        if not web_location(client_id) or urlsplit(client_id).path == "/":
            return None
        cached = self.cache.get(client_id)
        if cached and cached[0] > monotonic():
            return cached[1]
        try:
            async with asyncio.timeout(6), self.slots:
                data, ttl = await fetch_document(client_id)
            client = parse_client(client_id, data, self.allowed)
            if client and ttl:
                self.cache[client_id] = (monotonic() + ttl, client)
                if len(self.cache) > 128:
                    self.cache.popitem(last=False)
            return client
        except (aiohttp.ClientError, OSError, ValueError, TypeError, RecursionError):
            return None
