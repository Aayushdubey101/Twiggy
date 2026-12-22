"""Application startup and shutdown lifecycle hooks."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from twiggy.config import get_settings
from twiggy.core.logging import configure_logging
from twiggy.database.session import dispose_engine
from twiggy.integrations.redis import close_redis_client
from twiggy.modules.mcp.server import mcp_server

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Configure logging, start MCP session manager, and dispose resources on shutdown."""
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)
    logger.info("Starting %s (%s)", settings.app_name, settings.app_env)
    async with mcp_server.session_manager.run():
        yield
    await close_redis_client()
    await dispose_engine()
    logger.info("Shutting down %s", settings.app_name)
