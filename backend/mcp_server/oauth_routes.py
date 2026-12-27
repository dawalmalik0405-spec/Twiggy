"""MCP discovery, SDK endpoints and an isolated first-party sign-in form."""

import re
from html import escape
from secrets import compare_digest, token_urlsafe
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from mcp.server.auth.routes import build_metadata, cors_middleware, create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from pydantic import AnyHttpUrl, ValidationError
from starlette.datastructures import URL, MutableHeaders

from app.config import WebSettings
from app.schemas import Login
from app.services.auth import Unauthorized

from .client_metadata import SCOPES
from .oauth import TwiggyOAuth

COOKIE = "twiggy_consent"


async def consent(request: Request, flow: str):
    provider = request.app.state.oauth
    row = await provider.pending(flow)
    if not row:
        raise HTTPException(
            400, "Connection request expired. Restart in your assistant."
        )
    message = ""
    if request.method == "POST":
        form = await request.form()
        csrf = request.cookies.get(COOKIE, "")
        if (
            request.headers.get("origin") != provider.origin
            or not csrf
            or not compare_digest(csrf.encode(), str(form.get("csrf", "")).encode())
            or form.get("decision") not in ("allow", "deny")
        ):
            raise HTTPException(403, "Invalid consent request")
        user = None
        if form["decision"] == "allow":
            try:
                login = Login(email=form.get("email"), password=form.get("password"))
                user = await provider.auth.authenticate(login)
            except (ValidationError, Unauthorized):
                message = "Check your email and password, then try again."
        if not message:
            target = await provider.decide(flow, user)
            if not target:
                raise HTTPException(400, "Connection request already used.")
            response = RedirectResponse(
                target, status_code=303, headers={"Referrer-Policy": "no-referrer"}
            )
            response.delete_cookie(COOKIE, path="/oauth/consent")
            return response

    csrf = token_urlsafe(32)
    callback = escape(row["params"]["redirect_uri"])
    host = escape(urlsplit(row["params"]["redirect_uri"]).netloc)
    if row["client_id"].startswith("https://"):
        identity = "Client metadata from " + escape(urlsplit(row["client_id"]).netloc)
    elif row["params"]["redirect_uri"] in provider.callbacks:
        identity = "Configured callback"
    else:
        identity = (
            "Unverified application. Only approve if you initiated this connection."
        )
    duration = "up to 14 days" if "offline_access" in row["scopes"] else "15 minutes"
    response = HTMLResponse(
        f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Connect to Twiggy</title>
    <style>body{{font:16px/1.5 system-ui;color:#272220;background:#fff8ef;margin:6vh auto;padding:1rem;max-width:28rem}}
    main{{background:white;border:1px solid #e9ded6;padding:2rem;border-radius:20px;overflow-wrap:anywhere}}
    input,button{{display:block;box-sizing:border-box;font:inherit;padding:.7rem;width:100%;border-radius:9px;border:1px solid #ccc;margin:.3rem 0 1rem}}
    button{{background:#ab3508;color:white;cursor:pointer;font-weight:bold}}button:last-child{{background:white;color:#333}}</style>
    <main><h1>Connect to Twiggy</h1>
    <p>{identity}</p><p>Send access to <strong>{host}</strong>?</p><small>{callback}</small>
    <p>For {duration}, this assistant can search food, view favourites, read and change your cart, preview, place, track and cancel orders on your account.</p>
    <p role="alert">{message}</p>
    <form method="post"><input type="hidden" name="csrf" value="{csrf}">
    <label>Twiggy email<input type="email" name="email" autocomplete="username" required></label>
    <label>Password<input type="password" name="password" autocomplete="current-password" required></label>
    <button name="decision" value="allow">Sign in and allow access</button>
    <button name="decision" value="deny" formnovalidate>Deny access</button></form></main></html>""",
        headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "same-origin",
            "X-Frame-Options": "DENY",
        },
    )
    response.set_cookie(
        COOKIE,
        csrf,
        max_age=300,
        path="/oauth/consent",
        httponly=True,
        secure=provider.origin.startswith("https:"),
        samesite="strict",
    )
    return response


def install_oauth(app: FastAPI, settings: WebSettings):
    provider = TwiggyOAuth(settings)
    app.state.oauth = provider

    @app.get("/.well-known/oauth-protected-resource/mcp")
    @app.get("/.well-known/oauth-protected-resource")
    async def metadata():
        return {
            "resource": provider.resource,
            "authorization_servers": [provider.issuer],
            "scopes_supported": SCOPES,
            "bearer_methods_supported": ["header"],
        }

    @app.middleware("http")
    async def oauth_protocol(request: Request, call_next):
        # SDK 1.30 parses resource but does not compare it to this MCP server.
        if request.method == "POST" and request.url.path in {"/token", "/revoke"}:
            if (
                request.headers.get("content-type", "").split(";")[0]
                != "application/x-www-form-urlencoded"
            ):
                return JSONResponse({"error": "invalid_request"}, 400)
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 16384:
                    return JSONResponse({"error": "invalid_request"}, 413)
            values = parse_qs(body.decode(errors="replace"), keep_blank_values=True)
            # SDK 1.30 requires this field even for public-client revocation.
            # Its authenticator still verifies credentials for confidential clients.
            if request.url.path == "/revoke" and "client_secret" not in values:
                body.extend(b"&client_secret=")
                MutableHeaders(scope=request.scope)["content-length"] = str(len(body))
            request._body = bytes(body)
            if values.get("resource", [provider.resource]) != [provider.resource]:
                return JSONResponse({"error": "invalid_target"}, 400)
            if any(len(v) != 1 for v in values.values()) or (
                "code_verifier" in values
                and not re.fullmatch(
                    r"[a-zA-Z0-9._~-]{43,128}", values["code_verifier"][0]
                )
            ):
                return JSONResponse({"error": "invalid_request"}, 400)
        response = await call_next(request)
        # RFC 9207 covers both SDK error redirects and our consent decisions.
        # The internal redirect to the login form is not a client response.
        if request.url.path in {
            "/authorize",
            "/oauth/consent",
        } and response.status_code in {302, 303}:
            location = URL(response.headers["location"])
            query = parse_qs(location.query)
            if "code" in query or "error" in query:
                response.headers["location"] = str(
                    location.include_query_params(iss=provider.issuer)
                )
        return response

    app.add_api_route(
        "/oauth/consent", consent, methods=["GET", "POST"], include_in_schema=False
    )
    registration = ClientRegistrationOptions(
        enabled=True, valid_scopes=SCOPES, default_scopes=SCOPES
    )
    revocation = RevocationOptions(enabled=True)
    issuer = AnyHttpUrl(provider.issuer)
    # SDK 1.30's metadata model does not expose the RFC 9207 flag.
    discovery = build_metadata(issuer, None, registration, revocation).model_dump(
        mode="json", exclude_none=True
    )
    discovery["authorization_response_iss_parameter_supported"] = True
    discovery["client_id_metadata_document_supported"] = True
    discovery["token_endpoint_auth_methods_supported"].append("none")
    discovery["revocation_endpoint_auth_methods_supported"].append("none")

    async def issuer_metadata(request: Request):
        return JSONResponse(discovery)

    for route in create_auth_routes(
        provider,
        issuer,
        client_registration_options=registration,
        revocation_options=revocation,
    ):
        if route.path == "/.well-known/oauth-authorization-server":
            route.app = cors_middleware(issuer_metadata, ["GET", "OPTIONS"])
        app.router.routes.append(route)
