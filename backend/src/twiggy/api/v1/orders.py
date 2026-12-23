"""Authenticated order preview, placement, tracking, and cancellation API routes."""

import asyncio
import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.database.session import get_session_factory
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


@router.get("/stream")
async def stream_order_updates(
    current_user: CurrentUserDep,
    limit: int = Query(default=5, ge=1, le=20),
) -> StreamingResponse:
    """Push live order status changes to the authenticated user over SSE."""

    async def event_stream() -> AsyncIterator[str]:
        last_seen: dict[str, str] = {}
        seeded = False
        # Cap each SSE connection cleanly (120 * 5s = 10 min) to avoid leaked sockets.
        for _ in range(120):
            try:
                async with get_session_factory()() as session:
                    orders = await OrderService(session).list_orders(current_user, limit=limit)
                if not seeded:
                    last_seen = {str(o.id): o.status for o in orders}
                    seeded = True
                    yield "event: ready\ndata: {\"status\":\"listening\"}\n\n"
                else:
                    emitted = False
                    for ord_item in orders:
                        oid = str(ord_item.id)
                        if last_seen.get(oid) != ord_item.status:
                            last_seen[oid] = ord_item.status
                            yield (
                                "event: order_update\ndata: "
                                f"{json.dumps(ord_item.model_dump(mode='json'))}\n\n"
                            )
                            emitted = True
                    if not emitted:
                        yield ": keepalive\n\n"
            except Exception:
                yield ": retry\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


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
