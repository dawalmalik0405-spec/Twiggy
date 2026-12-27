"""Mongo-backed authorization provider for the MCP SDK's OAuth handlers."""

import hashlib
import hmac
import re
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from bson import ObjectId
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl

from app.config import WebSettings
from app.services.auth import Unauthorized

from .client_metadata import SCOPES, MetadataClients, web_location


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def now():
    return datetime.now(UTC)


class TwiggyOAuth:
    def __init__(self, settings: WebSettings):
        origin = AnyHttpUrl(settings.oauth_origin)
        local = settings.environment != "production"
        if (
            origin.path != "/"
            or origin.query
            or origin.fragment
            or origin.username
            or origin.password
            or (
                origin.scheme != "https"
                and not (local and origin.host in {"localhost", "127.0.0.1"})
            )
        ):
            raise ValueError(
                "OAUTH_ORIGIN must be an HTTPS origin or local development URL"
            )
        self.origin = str(origin).rstrip("/")
        # Match the SDK's serialized issuer exactly, including the root slash.
        self.issuer = str(origin)
        self.resource = self.origin + "/mcp"
        self.callbacks = set(settings.oauth_redirect_uris)
        if local and not self.callbacks:
            self.callbacks.add("http://localhost:6274/oauth/callback")
        for uri in self.callbacks:
            url = AnyHttpUrl(uri)
            if (
                url.fragment
                or url.username
                or url.password
                or (
                    url.scheme != "https"
                    and not (local and url.host in {"localhost", "127.0.0.1"})
                )
            ):
                raise ValueError("Unsafe OAuth callback")
        self.key = settings.jwt_secret.get_secret_value().encode()
        self.metadata = MetadataClients(self.callbacks)
        self.open_registration = settings.oauth_open_registration

    async def start(self, db, auth):
        self.auth = auth
        self.clients = db.oauth_clients
        self.grants = db.oauth_grants
        await self.grants.create_index("expiry", expireAfterSeconds=0)
        for field in ("access", "refresh"):
            await self.grants.create_index(field, unique=True, sparse=True)

    def secret(self, client_id):
        return hmac.digest(
            self.key, ("twiggy-oauth-client:" + client_id).encode(), "sha256"
        ).hex()

    async def register_client(self, client_info: OAuthClientInformationFull):
        urls = [str(url) for url in client_info.redirect_uris or []]
        unlisted = not set(urls) <= self.callbacks
        if not 1 <= len(urls) <= 16 or (
            unlisted
            and not (
                self.open_registration
                and all(web_location(url, desktop=True) for url in urls)
            )
        ):
            raise RegistrationError(
                "invalid_redirect_uri", "Use a configured Twiggy callback."
            )
        if client_info.token_endpoint_auth_method not in {
            "none",
            "client_secret_basic",
            "client_secret_post",
        }:
            raise RegistrationError("invalid_client_metadata")
        if client_info.token_endpoint_auth_method != "none":
            client_info.client_secret = self.secret(client_info.client_id)
        await self.clients.insert_one(
            {
                "_id": client_info.client_id,
                "issuer": self.origin,
                "unlisted": unlisted,
                "data": client_info.model_dump(
                    mode="json", exclude={"client_secret", "jwks", "contacts"}
                ),
            }
        )

    async def get_client(self, client_id: str):
        if client_id.startswith("https://"):
            return await self.metadata.resolve(client_id)
        row = await self.clients.find_one({"_id": client_id, "issuer": self.origin})
        if not row:
            return None
        if not set(row["data"]["redirect_uris"]) <= self.callbacks and not (
            self.open_registration and row.get("unlisted")
        ):
            return None
        client = OAuthClientInformationFull(**row["data"])
        if client.token_endpoint_auth_method != "none":
            client.client_secret = self.secret(client_id)
        return client

    async def authorize(self, client, params: AuthorizationParams):
        if not params.redirect_uri_provided_explicitly or params.redirect_uri not in (
            client.redirect_uris or []
        ):
            raise AuthorizeError(
                "invalid_request", "Specify a registered redirect URI."
            )
        if params.resource not in (None, self.resource) or not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", params.code_challenge
        ):
            raise AuthorizeError(
                "invalid_request", "Check the MCP resource and S256 challenge."
            )
        scopes = params.scopes or (client.scope or "twiggy").split()
        if "twiggy" not in scopes or not set(scopes) <= set(SCOPES):
            raise AuthorizeError("invalid_scope")
        handle = token_urlsafe(32)
        await self.grants.insert_one(
            {
                "_id": digest(handle),
                "stage": "pending",
                "client_id": client.client_id,
                "resource": self.resource,
                "scopes": scopes,
                "params": params.model_dump(mode="json"),
                "expiry": now() + timedelta(minutes=5),
            }
        )
        return self.origin + "/oauth/consent?flow=" + handle

    def active(self, stage, **fields):
        return {
            "stage": stage,
            "resource": self.resource,
            "expiry": {"$gt": now()},
            **fields,
        }

    async def valid_callback(self, row):
        if not row:
            return False
        client = await self.get_client(row["client_id"])
        return client is not None and row["params"]["redirect_uri"] in {
            str(uri) for uri in client.redirect_uris or []
        }

    async def pending(self, flow):
        row = await self.grants.find_one(self.active("pending", _id=digest(flow)))
        if await self.valid_callback(row):
            return row
        return None

    async def decide(self, flow, user):
        row = await self.grants.find_one_and_delete(
            self.active("pending", _id=digest(flow))
        )
        if not await self.valid_callback(row):
            return None
        params = row["params"]
        redirect = params["redirect_uri"]
        if not user:
            return construct_redirect_uri(
                redirect, error="access_denied", state=params["state"]
            )
        code = token_urlsafe(32)
        await self.grants.insert_one(
            {
                **row,
                "_id": digest(code),
                "stage": "code",
                "subject": str(user["_id"]),
                "expiry": now() + timedelta(seconds=90),
            }
        )
        return construct_redirect_uri(redirect, code=code, state=params["state"])

    async def load_authorization_code(self, client, authorization_code):
        row = await self.grants.find_one(
            self.active(
                "code", _id=digest(authorization_code), client_id=client.client_id
            )
        )
        if row and row["params"]["redirect_uri"] in {
            str(uri) for uri in client.redirect_uris or []
        }:
            return AuthorizationCode(
                **{
                    **row["params"],
                    "code": authorization_code,
                    "client_id": client.client_id,
                    "resource": self.resource,
                    "scopes": row["scopes"],
                    "expires_at": row["expiry"].timestamp(),
                    "subject": row["subject"],
                }
            )

    async def exchange_authorization_code(self, client, authorization_code):
        query = self.active(
            "code", _id=digest(authorization_code.code), client_id=client.client_id
        )
        return await self.issue(
            query, authorization_code.scopes, now() + timedelta(days=14)
        )

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        query = self.active(
            "issued", refresh=digest(refresh_token.token), client_id=client.client_id
        )
        return await self.issue(
            query, scopes, datetime.fromtimestamp(refresh_token.expires_at, UTC)
        )

    async def issue(self, query, scopes, expiry):
        if "twiggy" not in scopes:
            raise TokenError("invalid_scope")
        seconds = min(900, int((expiry - now()).total_seconds()))
        if seconds <= 0:
            raise TokenError("invalid_grant")
        access = "tw_mcp_" + token_urlsafe(32)
        refresh = token_urlsafe(48) if "offline_access" in scopes else None
        access_expiry = now() + timedelta(seconds=seconds)
        fields = {
            "access": digest(access),
            "access_expiry": access_expiry,
            "stage": "issued",
            "scopes": scopes,
            "expiry": expiry if refresh else access_expiry,
        }
        update = {"$set": fields, "$unset": {"params": ""}}
        if refresh:
            fields["refresh"] = digest(refresh)
        else:
            update["$unset"]["refresh"] = ""
        # Only one request can consume a given code or refresh token.
        result = await self.grants.update_one(query, update)
        if not result.matched_count:
            raise TokenError("invalid_grant")
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=seconds,
            refresh_token=refresh,
            scope=" ".join(scopes),
        )

    async def load_refresh_token(self, client, refresh_token):
        row = await self.grants.find_one(
            self.active(
                "issued", refresh=digest(refresh_token), client_id=client.client_id
            )
        )
        if row:
            return RefreshToken(
                token=refresh_token,
                client_id=client.client_id,
                subject=row["subject"],
                resource=self.resource,
                scopes=row["scopes"],
                expires_at=int(row["expiry"].timestamp()),
            )

    async def load_access_token(self, token):
        row = await self.grants.find_one(
            self.active("issued", access=digest(token), access_expiry={"$gt": now()})
        )
        if row:
            return AccessToken(
                token=token,
                client_id=row["client_id"],
                subject=row["subject"],
                resource=self.resource,
                scopes=row["scopes"],
                expires_at=int(row["access_expiry"].timestamp()),
            )

    async def customer(self, token):
        grant = await self.load_access_token(token)
        if (
            grant
            and "twiggy" in grant.scopes
            and (
                grant.client_id.startswith("https://")
                or await self.get_client(grant.client_id)
            )
        ):
            user = await self.auth.users.by_id(ObjectId(grant.subject))
            if user:
                return user
        raise Unauthorized

    async def revoke_token(self, token):
        field = "access" if isinstance(token, AccessToken) else "refresh"
        await self.grants.delete_one(
            {field: digest(token.token), "client_id": token.client_id}
        )
