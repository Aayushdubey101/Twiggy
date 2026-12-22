"""Liveness and readiness health check endpoints."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from twiggy.database.session import get_engine

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Response payload for health probes."""

    status: str
    service: str
    timestamp: str
    checks: dict[str, str] = {}


@router.get("/health/live", response_model=HealthResponse)
async def liveness_check() -> HealthResponse:
    """Confirm the API process is running."""
    return HealthResponse(
        status="ok",
        service="twiggy-backend",
        timestamp=datetime.now(UTC).isoformat(),
    )


@router.get("/health/ready", response_model=HealthResponse)
async def readiness_check() -> HealthResponse | JSONResponse:
    """Confirm PostgreSQL connectivity before serving traffic."""
    db_status = "ok"
    try:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Database readiness check failed")
        db_status = "unavailable"

    payload = HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        service="twiggy-backend",
        timestamp=datetime.now(UTC).isoformat(),
        checks={"database": db_status},
    )
    if db_status != "ok":
        return JSONResponse(status_code=503, content=payload.model_dump())
    return payload
