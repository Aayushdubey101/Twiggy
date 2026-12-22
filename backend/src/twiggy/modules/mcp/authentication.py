"""ASGI Bearer-token authentication wrapper for the remote /mcp endpoint."""

import json
from typing import Any
from uuid import UUID

from twiggy.api.middleware.authentication import extract_bearer_token
from twiggy.core.exceptions import AuthenticationError
from twiggy.modules.auth.token_service import decode_access_token
from twiggy.modules.mcp.context import reset_current_mcp_user_id, set_current_mcp_user_id


class MCPBearerAuthMiddleware:
    """Validates Bearer JWT tokens on every MCP HTTP request before invoking tools."""

    def __init__(self, app: Any) -> None:
        self._app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return

        headers = {
            k.decode("latin1").lower(): v.decode("latin1")
            for k, v in scope.get("headers", [])
        }
        try:
            raw_token = extract_bearer_token(headers.get("authorization"))
            payload = decode_access_token(raw_token)
            user_id = UUID(str(payload["sub"]))
        except AuthenticationError as exc:
            body = json.dumps(
                {"error": {"code": exc.code, "message": exc.message}}
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        token = set_current_mcp_user_id(user_id)
        try:
            await self._app(scope, receive, send)
        finally:
            reset_current_mcp_user_id(token)
