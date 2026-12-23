"""Separate secure payment status & confirmation API (zero LLM exposure)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.core.exceptions import ConflictError, NotFoundError
from twiggy.database.models.payment import Payment
from twiggy.database.models.restaurant import Restaurant
from twiggy.dependencies import DbSessionDep
from twiggy.modules.orders.service import OrderService

router = APIRouter(prefix="/payments", tags=["payments"])


async def _get_or_create_payment(
    session: Any,
    *,
    user_id: UUID,
    order_id: UUID,
    amount_paise: int,
    order_status: str,
) -> Payment:
    res = await session.execute(select(Payment).where(Payment.order_id == order_id))
    payment: Payment | None = res.scalar_one_or_none()
    if payment is not None:
        return payment

    initial_status = "failed" if order_status == "CANCELLED" else "pending"
    payment = Payment(
        order_id=order_id,
        user_id=user_id,
        amount_paise=amount_paise,
        status=initial_status,
        payment_link=f"/orders/{order_id}?pay=1",
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


@router.get("/{order_id}")
async def get_payment_status(
    order_id: UUID,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> dict[str, Any]:
    """Return payment status and checkout link for an order owned by the user."""
    order = await OrderService(session).get_order(current_user, order_id)
    payment = await _get_or_create_payment(
        session,
        user_id=current_user.id,
        order_id=order.id,
        amount_paise=order.total_paise,
        order_status=order.status,
    )
    return {
        "order_id": str(order.id),
        "payment_status": payment.status,
        "amount_paise": payment.amount_paise,
        "payment_link": payment.payment_link,
    }


@router.post("/{order_id}/confirm")
async def confirm_payment(
    order_id: UUID,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> dict[str, Any]:
    """Mark a pending order payment as paid on the separate payment channel."""
    order = await OrderService(session).get_order(current_user, order_id)
    if order.status == "CANCELLED":
        raise NotFoundError("Cancelled orders cannot be paid")
    # Pre-payment recheck: confirm restaurant is still active before accepting payment.
    rest_res = await session.execute(
        select(Restaurant).where(Restaurant.id == order.restaurant_id)
    )
    restaurant = rest_res.scalar_one_or_none()
    if restaurant is None or restaurant.status != "active":
        raise ConflictError("Restaurant is no longer active for payment")
    payment = await _get_or_create_payment(
        session,
        user_id=current_user.id,
        order_id=order.id,
        amount_paise=order.total_paise,
        order_status=order.status,
    )
    payment.status = "paid"
    payment.provider_ref = f"twiggy_pay_{str(order.id)[:8]}"
    await session.commit()
    await session.refresh(payment)
    return {
        "order_id": str(order.id),
        "payment_status": payment.status,
        "provider_ref": payment.provider_ref,
        "amount_paise": payment.amount_paise,
    }
