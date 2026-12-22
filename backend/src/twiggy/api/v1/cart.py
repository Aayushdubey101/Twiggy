"""Authenticated shopping cart API routes."""

from uuid import UUID

from fastapi import APIRouter

from twiggy.api.middleware.authentication import CurrentUserDep
from twiggy.dependencies import DbSessionDep
from twiggy.modules.cart.service import CartService
from twiggy.schemas.cart import AddToCartRequest, CartResponse, UpdateCartItemRequest

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
async def view_cart(current_user: CurrentUserDep, session: DbSessionDep) -> CartResponse:
    """Return the authenticated user's cart."""
    return await CartService(session).view_cart(current_user)


@router.post("/items", response_model=CartResponse)
async def add_to_cart(
    payload: AddToCartRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> CartResponse:
    """Add a dish to the user's cart after guardrail validation."""
    return await CartService(session).add_item(current_user, payload)


@router.patch("/items/{menu_item_id}", response_model=CartResponse)
async def update_cart_item(
    menu_item_id: UUID,
    payload: UpdateCartItemRequest,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> CartResponse:
    """Update the quantity of an existing cart item."""
    return await CartService(session).update_item_quantity(
        current_user,
        menu_item_id,
        payload.quantity,
    )


@router.delete("/items/{menu_item_id}", response_model=CartResponse)
async def remove_cart_item(
    menu_item_id: UUID,
    current_user: CurrentUserDep,
    session: DbSessionDep,
) -> CartResponse:
    """Remove a dish from the user's cart."""
    return await CartService(session).remove_item(current_user, menu_item_id)


@router.delete("", response_model=CartResponse)
async def clear_cart(current_user: CurrentUserDep, session: DbSessionDep) -> CartResponse:
    """Clear all items from the user's cart."""
    return await CartService(session).clear_cart(current_user)
