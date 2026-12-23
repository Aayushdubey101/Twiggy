"""PII-safe audit log writer for MCP and Genie tool invocations."""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.logging import request_id_var
from twiggy.database.models.tool_call_audit_log import ToolCallAuditLog

logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = {
    "password",
    "token",
    "authorization",
    "card",
    "cvv",
    "pin",
    "secret",
    "phone",
    "delivery_address",
    "address",
}


def sanitize_tool_args(args: dict[str, Any] | None) -> dict[str, Any]:
    """Mask sensitive fields before storing tool arguments in audit logs."""
    if not args:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in args.items():
        if key.strip().lower() in _SENSITIVE_KEYS:
            cleaned[key] = "***REDACTED***"
        else:
            cleaned[key] = value
    return cleaned


async def record_tool_audit_log(
    session: AsyncSession,
    *,
    user_id: UUID | None,
    channel: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    status: str = "ok",
    error_code: str | None = None,
    latency_ms: int = 0,
) -> None:
    """Persist a sanitized audit entry without breaking the user flow on errors."""
    try:
        session.add(
            ToolCallAuditLog(
                user_id=user_id,
                request_id=request_id_var.get() or None,
                channel=channel[:30],
                tool_name=tool_name[:80],
                sanitized_args=sanitize_tool_args(arguments),
                status=status[:20],
                error_code=error_code[:80] if error_code else None,
                latency_ms=max(0, latency_ms),
            )
        )
        await session.flush()
    except Exception:
        logger.debug("Audit log write skipped for %s", tool_name, exc_info=True)


def emit_trace_span(
    span_name: str,
    *,
    latency_ms: int,
    status: str = "ok",
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Emit a structured OpenTelemetry-compatible span log correlated by request_id."""
    span = {
        "span_name": span_name,
        "trace_id": request_id_var.get() or f"local-{int(time.time() * 1000)}",
        "status": status,
        "latency_ms": max(0, latency_ms),
        "attributes": sanitize_tool_args(attributes),
    }
    logger.info("trace_span=%s", span)
    return span
