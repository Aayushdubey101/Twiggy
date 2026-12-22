"""Pydantic schemas for Twiggy Genie conversational ordering API."""

from typing import Any

from pydantic import BaseModel, Field


class GenieChatRequest(BaseModel):
    """User message sent to Twiggy Genie."""

    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=128)


class ToolCallTraceItem(BaseModel):
    """Visible trace entry emitted whenever Genie invokes a commerce tool."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    summary: str = ""


class GenieCard(BaseModel):
    """Structured UI card derived strictly from authoritative tool JSON outputs."""

    card_type: str  # restaurant | dish | order_preview | order_status
    data: dict[str, Any] = Field(default_factory=dict)


class GenieChatResponse(BaseModel):
    """Structured response returned by POST /api/v1/genie/chat."""

    reply: str
    conversation_id: str
    tool_trace: list[ToolCallTraceItem] = Field(default_factory=list)
    cards: list[GenieCard] = Field(default_factory=list)
    grounded: bool = True
    cart_item_count: int = 0
    cart_subtotal_paise: int = 0
