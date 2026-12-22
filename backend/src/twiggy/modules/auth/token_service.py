"""JWT Bearer token creation and verification."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt

from twiggy.config import get_settings
from twiggy.core.exceptions import AuthenticationError

ALGORITHM = "HS256"


def create_access_token(
    *,
    user_id: UUID,
    is_eval_user: bool = False,
    expires_minutes: int | None = None,
) -> str:
    """Issue a signed JWT Bearer token bound to a specific user ID."""
    settings = get_settings()
    ttl = expires_minutes or (
        settings.eval_token_expire_minutes if is_eval_user else settings.access_token_expire_minutes
    )
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "is_eval": is_eval_user,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, settings.auth_secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT Bearer token."""
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.auth_secret_key,
            algorithms=[ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Authentication token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token") from exc

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        raise AuthenticationError("Token is missing subject claim")
    try:
        UUID(sub)
    except ValueError as exc:
        raise AuthenticationError("Token subject is invalid") from exc
    return payload
