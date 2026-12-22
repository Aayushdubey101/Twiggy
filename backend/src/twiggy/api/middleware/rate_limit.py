"""Redis-backed fixed-window rate limiting middleware with fail-open safety."""

import json
import logging
import time
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from twiggy.config import get_settings
from twiggy.integrations.redis import get_redis_client

logger = logging.getLogger(__name__)

_AUTH_PREFIXES = ("/api/v1/auth/", "/api/eval/token")
_EXEMPT_PREFIXES = ("/health/", "/api/v1/health/")


def _client_identifier(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies per-client per-minute request limits backed by Redis."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            res: Response = await call_next(request)
            return res

        path = request.url.path
        if any(path.startswith(prefix) for prefix in _EXEMPT_PREFIXES):
            exempt_res: Response = await call_next(request)
            return exempt_res

        is_auth = any(path.startswith(prefix) for prefix in _AUTH_PREFIXES)
        limit = (
            settings.rate_limit_auth_per_minute
            if is_auth
            else settings.rate_limit_default_per_minute
        )
        bucket = "auth" if is_auth else "api"
        window = int(time.time() // 60)
        key = f"twiggy:rl:{bucket}:{_client_identifier(request)}:{window}"

        try:
            client = get_redis_client()
            current = int(await client.incr(key))
            if current == 1:
                await client.expire(key, 65)
        except Exception:
            logger.warning("Redis rate limiter unavailable; failing open", exc_info=True)
            fallback_res: Response = await call_next(request)
            return fallback_res

        if current > limit:
            retry_after = max(1, 60 - int(time.time() % 60))
            body = json.dumps(
                {
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": f"Rate limit exceeded ({limit}/min). Try again shortly.",
                    }
                }
            )
            return Response(
                content=body,
                status_code=429,
                media_type="application/json",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response: Response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - current))
        return response
