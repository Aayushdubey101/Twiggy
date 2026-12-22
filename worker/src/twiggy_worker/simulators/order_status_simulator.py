"""Order lifecycle status simulator backed by PostgreSQL persistence."""

import asyncio
import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from twiggy_worker.reliability.idempotency import has_order_transition

from twiggy.core.enums import OrderStatus
from twiggy.database.models.order import Order
from twiggy.database.models.order_event import OrderEvent
from twiggy.modules.orders.status_manager import next_simulated_status

logger = logging.getLogger(__name__)


async def advance_order_once(
    session: AsyncSession,
    order_id: UUID,
    *,
    source: str = "order_simulator",
) -> str | None:
    """Advance an order by one lifecycle step idempotently.

    Returns the new status value if a transition occurred, or None if the order
    is missing, cancelled, already delivered, or already transitioned.
    """
    result = await session.execute(
        select(Order).where(Order.id == order_id).with_for_update()
    )
    order = result.scalar_one_or_none()
    if order is None:
        logger.warning("Order %s not found for simulation", order_id)
        return None

    if order.status in (OrderStatus.CANCELLED.value, OrderStatus.DELIVERED.value):
        return None

    next_status = next_simulated_status(order.status)
    if next_status is None:
        return None

    if await has_order_transition(session, order_id=order.id, to_status=next_status.value):
        return None

    previous_status = order.status
    order.status = next_status.value
    session.add(
        OrderEvent(
            order_id=order.id,
            from_status=previous_status,
            to_status=next_status.value,
            source=source,
            metadata_json={"simulated": True},
        )
    )
    await session.commit()
    logger.info("Simulated order %s: %s -> %s", order.id, previous_status, next_status.value)
    return next_status.value


def compute_dynamic_step_delays(
    estimated_delivery_minutes: int,
    *,
    speed_multiplier: float = 1.0,
) -> tuple[float, float, float, float]:
    """Compute fast realistic step delays (s) for accept, start-prep, dispatch, and deliver.

    Guarantees:
    - PLACED -> ACCEPTED: 30s to 60s
    - ACCEPTED -> PREPARING: 20s to 35s
    - PREPARING -> OUT_FOR_DELIVERY: 60s to 120s (1-2 mins kitchen prep)
    - OUT_FOR_DELIVERY -> DELIVERED: max 10 mins (600s), even for 40+ min ETAs
    """
    safe_eta_mins = max(5, estimated_delivery_minutes)
    safe_speed = max(0.5, speed_multiplier)

    accept_delay = min(60.0, max(30.0, safe_eta_mins * 1.25))
    start_prep_delay = min(35.0, max(20.0, safe_eta_mins * 0.8))
    prep_done_delay = min(120.0, max(60.0, safe_eta_mins * 2.5))
    delivery_delay = min(600.0, max(120.0, safe_eta_mins * 15.0))

    return (
        round(accept_delay / safe_speed, 2),      # ACCEPTED (30s - 60s)
        round(start_prep_delay / safe_speed, 2),  # PREPARING (20s - 35s)
        round(prep_done_delay / safe_speed, 2),   # OUT_FOR_DELIVERY (1 - 2 mins)
        round(delivery_delay / safe_speed, 2),    # DELIVERED (max 10 mins)
    )


async def simulate_order_lifecycle(
    session_factory: async_sessionmaker[AsyncSession],
    order_id: UUID,
    *,
    estimated_delivery_minutes: int = 30,
    speed_multiplier: float = 15.0,
    step_delay_seconds: float | None = None,
) -> list[str]:
    """Run an order through remaining simulation states until terminal or cancelled."""
    delays = (
        (step_delay_seconds,) * 4
        if step_delay_seconds is not None
        else compute_dynamic_step_delays(
            estimated_delivery_minutes,
            speed_multiplier=speed_multiplier,
        )
    )
    transitions: list[str] = []
    for delay in delays:
        if delay > 0:
            await asyncio.sleep(delay)
        async with session_factory() as session:
            new_status = await advance_order_once(session, order_id)
        if new_status is None:
            break
        transitions.append(new_status)
        if new_status == OrderStatus.DELIVERED.value:
            break
    return transitions
