"""Customer support ticket and simulated refund lifecycle service."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.enums import OrderStatus
from twiggy.core.exceptions import NotFoundError
from twiggy.database.models.order_event import OrderEvent
from twiggy.database.models.support_ticket import SupportTicket
from twiggy.database.models.user import User
from twiggy.database.repositories.order_repository import OrderRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.schemas.support import (
    CreateSupportTicketRequest,
    RefundStatusResponse,
    RefundStep,
    SupportTicketResponse,
)

# Simulated refund stage offsets (seconds after cancellation)
_REFUND_VERIFY_SEC = 20
_REFUND_INITIATE_SEC = 40
_REFUND_CREDIT_SEC = 60


class SupportService:
    """Manages order-linked support tickets and cancelled-order refund tracking."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._orders = OrderRepository(session)
        self._restaurants = RestaurantRepository(session)

    async def create_ticket(
        self,
        user: User,
        payload: CreateSupportTicketRequest,
    ) -> SupportTicketResponse:
        order = await self._orders.get_by_id_for_user(payload.order_id, user.id)
        if order is None:
            raise NotFoundError("Order not found for your account")

        ticket_code = f"TWG-SUP-{uuid4().hex[:8].upper()}"
        ticket = SupportTicket(
            user_id=user.id,
            order_id=order.id,
            ticket_code=ticket_code,
            category=payload.category,
            description=payload.description.strip(),
            status="OPEN",
            resolution_note=(
                "Your complaint has been registered. Our support team will review it shortly."
            ),
        )
        self._session.add(ticket)
        await self._session.commit()
        await self._session.refresh(ticket)

        rest = await self._restaurants.get_by_id(order.restaurant_id)
        return SupportTicketResponse(
            id=ticket.id,
            ticket_code=ticket.ticket_code,
            order_id=ticket.order_id,
            restaurant_name=rest.name if rest else None,
            category=ticket.category,
            description=ticket.description,
            status=ticket.status,
            resolution_note=ticket.resolution_note,
            created_at=ticket.created_at,
        )

    async def list_tickets(self, user: User) -> list[SupportTicketResponse]:
        stmt = (
            select(SupportTicket)
            .where(SupportTicket.user_id == user.id)
            .order_by(SupportTicket.created_at.desc())
            .limit(50)
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        out: list[SupportTicketResponse] = []
        for t in rows:
            order = await self._orders.get_by_id_for_user(t.order_id, user.id)
            rest = (
                await self._restaurants.get_by_id(order.restaurant_id)
                if order is not None
                else None
            )
            out.append(
                SupportTicketResponse(
                    id=t.id,
                    ticket_code=t.ticket_code,
                    order_id=t.order_id,
                    restaurant_name=rest.name if rest else None,
                    category=t.category,
                    description=t.description,
                    status=t.status,
                    resolution_note=t.resolution_note,
                    created_at=t.created_at,
                )
            )
        return out

    async def get_refund_status(self, user: User, order_id: UUID) -> RefundStatusResponse:
        order = await self._orders.get_by_id_for_user(order_id, user.id)
        if order is None:
            raise NotFoundError("Order not found for your account")

        if order.status != OrderStatus.CANCELLED.value:
            return RefundStatusResponse(
                order_id=order.id,
                order_status=order.status,
                is_cancelled=False,
                refund_amount_paise=0,
                refund_ref_id=None,
                current_stage="NOT_APPLICABLE",
                summary=f"This order is currently {order.status.replace('_', ' ')}. Refunds apply only to cancelled orders.",
                steps=[],
            )

        cancel_evt_stmt = (
            select(OrderEvent)
            .where(
                OrderEvent.order_id == order.id,
                OrderEvent.to_status == OrderStatus.CANCELLED.value,
            )
            .order_by(OrderEvent.created_at.desc())
            .limit(1)
        )
        cancel_evt = (await self._session.execute(cancel_evt_stmt)).scalar_one_or_none()
        cancelled_at = cancel_evt.created_at if cancel_evt is not None else order.updated_at
        if cancelled_at.tzinfo is None:
            cancelled_at = cancelled_at.replace(tzinfo=UTC)

        elapsed_sec = max(0.0, (datetime.now(UTC) - cancelled_at).total_seconds())
        ref_id = f"REF-{str(order.id).split('-')[0].upper()}"
        amount_inr = f"₹{order.total_paise / 100:.2f}"

        verified = elapsed_sec >= _REFUND_VERIFY_SEC
        initiated = elapsed_sec >= _REFUND_INITIATE_SEC
        credited = elapsed_sec >= _REFUND_CREDIT_SEC

        steps = [
            RefundStep(
                key="CANCELLED",
                label="Cancellation Confirmed",
                detail="Your order cancellation has been accepted.",
                completed=True,
                timestamp=cancelled_at,
            ),
            RefundStep(
                key="VERIFIED",
                label="Eligibility Checked & Verified",
                detail="Cancellation eligibility verified against restaurant status.",
                completed=verified,
                timestamp=cancelled_at + timedelta(seconds=_REFUND_VERIFY_SEC) if verified else None,
            ),
            RefundStep(
                key="INITIATED",
                label="Refund Initiated",
                detail=f"Refund of {amount_inr} sent for processing (Ref: {ref_id}).",
                completed=initiated,
                timestamp=cancelled_at + timedelta(seconds=_REFUND_INITIATE_SEC) if initiated else None,
            ),
            RefundStep(
                key="CREDITED",
                label="Refund Credited to Your Bank Account",
                detail=f"{amount_inr} has been processed back to your original payment source.",
                completed=credited,
                timestamp=cancelled_at + timedelta(seconds=_REFUND_CREDIT_SEC) if credited else None,
            ),
        ]

        if credited:
            current_stage = "CREDITED"
            summary = f"Refund successful! {amount_inr} has been credited to your account (Ref: {ref_id})."
        elif initiated:
            current_stage = "INITIATED"
            summary = f"Refund of {amount_inr} initiated (Ref: {ref_id}). Crediting shortly (typically 2-3 business days)."
        elif verified:
            current_stage = "VERIFIED"
            summary = f"Your refund eligibility was checked & verified. Refund of {amount_inr} is being initiated."
        else:
            current_stage = "CANCELLED"
            summary = f"Cancellation confirmed. Checking refund eligibility for {amount_inr}."

        return RefundStatusResponse(
            order_id=order.id,
            order_status=order.status,
            is_cancelled=True,
            refund_amount_paise=order.total_paise,
            refund_ref_id=ref_id,
            current_stage=current_stage,
            summary=summary,
            steps=steps,
        )
