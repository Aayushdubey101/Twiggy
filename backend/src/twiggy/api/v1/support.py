"""Customer support ticket and refund status API routes."""

from uuid import UUID

from fastapi import APIRouter, status

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.dependencies import DbSessionDep
from twiggy.modules.support.service import SupportService
from twiggy.schemas.support import (
    CreateSupportTicketRequest,
    RefundStatusResponse,
    SupportTicketResponse,
)

router = APIRouter(prefix="/support", tags=["support"])


@router.post("/tickets", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
async def create_support_ticket(
    payload: CreateSupportTicketRequest,
    user: CurrentUserDep,
    session: DbSessionDep,
) -> SupportTicketResponse:
    """Register a customer support complaint linked to a confirmed order."""
    return await SupportService(session).create_ticket(user, payload)


@router.get("/tickets", response_model=list[SupportTicketResponse])
async def list_support_tickets(
    user: CurrentUserDep,
    session: DbSessionDep,
) -> list[SupportTicketResponse]:
    """List all support tickets submitted by the authenticated user."""
    return await SupportService(session).list_tickets(user)


@router.get("/orders/{order_id}/refund", response_model=RefundStatusResponse)
async def get_order_refund_status(
    order_id: UUID,
    user: CurrentUserDep,
    session: DbSessionDep,
) -> RefundStatusResponse:
    """Return the simulated refund lifecycle status for a cancelled order."""
    return await SupportService(session).get_refund_status(user, order_id)
