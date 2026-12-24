"""Pydantic schemas for customer support tickets and simulated refund tracking."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

SupportCategory = Literal[
    "late_delivery",
    "missing_item",
    "wrong_item",
    "quality",
    "payment_refund",
    "other",
]


class CreateSupportTicketRequest(BaseModel):
    """Request to open a complaint or help ticket linked to a confirmed order."""

    order_id: UUID
    category: SupportCategory = "other"
    description: str = Field(min_length=5, max_length=1000)


class SupportTicketResponse(BaseModel):
    """Serialized customer support ticket."""

    id: UUID
    ticket_code: str
    order_id: UUID
    restaurant_name: str | None = None
    category: str
    description: str
    status: str
    resolution_note: str | None = None
    created_at: datetime


class RefundStep(BaseModel):
    """Single stage in the simulated refund lifecycle."""

    key: str
    label: str
    detail: str
    completed: bool
    timestamp: datetime | None = None


class RefundStatusResponse(BaseModel):
    """Honest simulated refund status for a cancelled order."""

    order_id: UUID
    order_status: str
    is_cancelled: bool
    refund_amount_paise: int = 0
    refund_ref_id: str | None = None
    current_stage: str
    summary: str
    note: str = "Demo simulation (real bank refunds typically take 2-3 business days)."
    steps: list[RefundStep] = Field(default_factory=list)
