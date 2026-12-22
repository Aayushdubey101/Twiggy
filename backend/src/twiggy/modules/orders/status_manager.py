"""Order lifecycle state transition rules."""

from twiggy.core.enums import OrderStatus

SIMULATION_SEQUENCE: tuple[OrderStatus, ...] = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)

CANCELLABLE_STATUSES: frozenset[str] = frozenset(
    {
        OrderStatus.PLACED.value,
        OrderStatus.ACCEPTED.value,
        OrderStatus.PREPARING.value,
    }
)


def can_cancel_order(status: str) -> bool:
    """Return True when an order is still eligible for user cancellation."""
    return status in CANCELLABLE_STATUSES


def next_simulated_status(current_status: str) -> OrderStatus | None:
    """Return the next lifecycle status for the order simulator, or None if terminal."""
    for idx, status in enumerate(SIMULATION_SEQUENCE[:-1]):
        if status.value == current_status:
            return SIMULATION_SEQUENCE[idx + 1]
    return None
