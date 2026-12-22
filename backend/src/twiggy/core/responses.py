"""Standard API response envelopes."""

from typing import Any

from pydantic import BaseModel, Field


class ErrorPayload(BaseModel):
    """Structured error body returned by all error handlers."""

    code: str
    message: str
    request_id: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorPayload
