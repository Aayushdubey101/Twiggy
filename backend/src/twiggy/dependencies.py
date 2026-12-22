"""FastAPI dependency providers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.config import Settings, get_settings
from twiggy.database.session import get_db_session


async def db_session_dependency() -> AsyncIterator[AsyncSession]:
    """Provide an async SQLAlchemy session."""
    async for session in get_db_session():
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[AsyncSession, Depends(db_session_dependency)]
