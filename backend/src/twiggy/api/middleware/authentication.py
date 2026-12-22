"""FastAPI Bearer token authentication dependency."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.exceptions import AuthenticationError
from twiggy.database.models.user import User
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.dependencies import db_session_dependency
from twiggy.modules.auth.token_service import decode_access_token


def extract_bearer_token(authorization: str | None) -> str:
    """Extract raw token string from an Authorization: Bearer <token> header."""
    if not authorization:
        raise AuthenticationError("Missing Authorization header")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthenticationError("Authorization header must use Bearer scheme")
    return parts[1].strip()


async def get_current_user(
    session: Annotated[AsyncSession, Depends(db_session_dependency)],
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    """Verify the Bearer JWT token and load the owning active user."""
    raw_token = extract_bearer_token(authorization)
    payload = decode_access_token(raw_token)
    user_id = UUID(str(payload["sub"]))

    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is invalid or inactive")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
