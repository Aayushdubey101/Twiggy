"""Async SQLAlchemy engine and session management."""

from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from twiggy.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL URLs for asyncpg (handles Neon TLS & PgBouncer poolers)."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    query_items = parse_qsl(parts.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}
    filtered_query: list[tuple[str, str]] = []
    use_ssl = False

    for key, value in query_items:
        lowered = key.lower()
        if lowered == "sslmode":
            if value.lower() not in {"disable", "allow", "prefer"}:
                use_ssl = True
            continue
        if lowered == "channel_binding":
            continue
        filtered_query.append((key, value))

    if use_ssl or "neon.tech" in host:
        connect_args["ssl"] = True
    if "-pooler." in host:
        connect_args["statement_cache_size"] = 0

    normalized = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_query), parts.fragment)
    )
    return normalized, connect_args


def get_engine() -> AsyncEngine:
    """Return the lazily initialized async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        db_url, connect_args = normalize_asyncpg_url(settings.database_url)
        _engine = create_async_engine(
            db_url,
            connect_args=connect_args,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout_seconds,
            echo=settings.app_debug,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the lazily initialized async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield a scoped async database session per request."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """Dispose the database engine during graceful application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
