"""Repository for shopping cart and cart item queries."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.database.models.cart import Cart
from twiggy.database.models.cart_item import CartItem


class CartRepository:
    """Data access methods for Cart and CartItem records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_id(self, user_id: UUID) -> Cart | None:
        result = await self._session.execute(select(Cart).where(Cart.user_id == user_id))
        return result.scalar_one_or_none()

    async def get_or_create_for_user(self, user_id: UUID) -> Cart:
        cart = await self.get_by_user_id(user_id)
        if cart is None:
            cart = Cart(user_id=user_id, version=1)
            self._session.add(cart)
            await self._session.flush()
        return cart

    async def list_items(self, cart_id: UUID) -> list[CartItem]:
        result = await self._session.execute(
            select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_item(self, cart_id: UUID, menu_item_id: UUID) -> CartItem | None:
        result = await self._session.execute(
            select(CartItem).where(
                CartItem.cart_id == cart_id,
                CartItem.menu_item_id == menu_item_id,
            )
        )
        return result.scalar_one_or_none()

    async def clear_items(self, cart_id: UUID) -> None:
        await self._session.execute(delete(CartItem).where(CartItem.cart_id == cart_id))
