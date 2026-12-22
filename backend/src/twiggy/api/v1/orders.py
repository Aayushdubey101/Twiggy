"""Authenticated order preview, placement, tracking, and cancellation API routes."""

from uuid import UUID

from fastapi import APIRouter, Query, status

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.dependencies import DbSessionDep
from twiggy.modules.orders.service import OrderService
from twiggy.schemas.order import (
    CancelOrderRequest,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
async def preview_order(
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> OrderPreviewResponse:
    """Validate the cart and generate a single-use expiring confirmation ID."""
    return await OrderService(session).preview_order(current_user)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    payload: PlaceOrderRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> OrderResponse:
    """Place an order atomically using a valid explicit confirmation ID."""
    return await OrderService(session).place_order(current_user, payload)


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    current_user: CurrentUserDep,
    session: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[OrderResponse]:
    """List orders belonging to the authenticated user."""
    return await OrderService(session).list_orders(current_user, limit=limit, offset=offset)


@router.get("/{order_id}", response_model=OrderResponse)
async def track_order(
    order_id: UUID,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> OrderResponse:
    """Retrieve status and timeline for an order owned by the authenticated user."""
    return await OrderService(session).get_order(current_user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: UUID,
    payload: CancelOrderRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> OrderResponse:
    """Cancel an eligible order owned by the authenticated user."""
    return await OrderService(session).cancel_order(
        current_user,
        order_id,
        reason=payload.reason,
    )
