"""Shopping cart domain service enforcing single-restaurant and guardrail rules."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.exceptions import ConflictError, NotFoundError
from twiggy.database.models.cart import Cart
from twiggy.database.models.cart_item import CartItem
from twiggy.database.models.user import User
from twiggy.database.repositories.cart_repository import CartRepository
from twiggy.database.repositories.menu_repository import MenuRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.modules.guardrails.engine import validate_item_for_user
from twiggy.schemas.cart import AddToCartRequest, CartItemResponse, CartResponse


class CartService:
    """Manages user-isolated shopping carts with version bumping on every mutation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._carts = CartRepository(session)
        self._menus = MenuRepository(session)
        self._restaurants = RestaurantRepository(session)

    async def view_cart(self, user: User) -> CartResponse:
        cart = await self._carts.get_or_create_for_user(user.id)
        return await self._serialize_cart(cart)

    async def add_item(self, user: User, payload: AddToCartRequest) -> CartResponse:
        item = await self._menus.get_by_id(payload.menu_item_id)
        if item is None:
            raise NotFoundError("Menu item not found")

        restaurant = await self._restaurants.get_by_id(item.restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found")

        # Revalidate restaurant status, availability, diet, and allergens deterministically.
        validate_item_for_user(user=user, restaurant=restaurant, item=item)

        cart = await self._carts.get_or_create_for_user(user.id)
        if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id:
            existing_items = await self._carts.list_items(cart.id)
            if existing_items:
                raise ConflictError(
                    "Your cart already contains items from another restaurant. "
                    "Clear the cart before switching restaurants.",
                    code="cart_restaurant_mismatch",
                )

        cart.restaurant_id = restaurant.id
        existing = await self._carts.get_item(cart.id, item.id)
        if existing is not None:
            existing.quantity += payload.quantity
            existing.unit_price_paise = item.price_paise
            if payload.spice_preference is not None:
                existing.spice_preference = payload.spice_preference
            if payload.special_instructions is not None:
                existing.special_instructions = payload.special_instructions
        else:
            self._session.add(
                CartItem(
                    cart_id=cart.id,
                    menu_item_id=item.id,
                    quantity=payload.quantity,
                    unit_price_paise=item.price_paise,
                    spice_preference=payload.spice_preference,
                    special_instructions=payload.special_instructions,
                )
            )

        # Bump cart version so any prior confirmation ID becomes invalid.
        cart.version += 1
        await self._session.commit()
        await self._session.refresh(cart)
        return await self._serialize_cart(cart)

    async def update_item_quantity(
        self,
        user: User,
        menu_item_id: UUID,
        quantity: int,
    ) -> CartResponse:
        cart = await self._carts.get_or_create_for_user(user.id)
        existing = await self._carts.get_item(cart.id, menu_item_id)
        if existing is None:
            raise NotFoundError("Cart item not found")

        existing.quantity = quantity
        cart.version += 1
        await self._session.commit()
        await self._session.refresh(cart)
        return await self._serialize_cart(cart)

    async def remove_item(self, user: User, menu_item_id: UUID) -> CartResponse:
        cart = await self._carts.get_or_create_for_user(user.id)
        existing = await self._carts.get_item(cart.id, menu_item_id)
        if existing is None:
            raise NotFoundError("Cart item not found")

        await self._session.delete(existing)
        await self._session.flush()
        remaining = await self._carts.list_items(cart.id)
        if not remaining:
            cart.restaurant_id = None
        cart.version += 1
        await self._session.commit()
        await self._session.refresh(cart)
        return await self._serialize_cart(cart)

    async def clear_cart(self, user: User) -> CartResponse:
        cart = await self._carts.get_or_create_for_user(user.id)
        await self._carts.clear_items(cart.id)
        cart.restaurant_id = None
        cart.version += 1
        await self._session.commit()
        await self._session.refresh(cart)
        return await self._serialize_cart(cart)

    async def _serialize_cart(self, cart: Cart) -> CartResponse:
        items = await self._carts.list_items(cart.id)
        restaurant_name: str | None = None
        if cart.restaurant_id is not None:
            restaurant = await self._restaurants.get_by_id(cart.restaurant_id)
            restaurant_name = restaurant.name if restaurant is not None else None

        serialized: list[CartItemResponse] = []
        subtotal = 0
        total_qty = 0

        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            dish_name = menu_item.name if menu_item is not None else "Unknown dish"
            unit_price = menu_item.price_paise if menu_item is not None else line.unit_price_paise
            line_total = unit_price * line.quantity
            subtotal += line_total
            total_qty += line.quantity
            serialized.append(
                CartItemResponse(
                    id=line.id,
                    menu_item_id=line.menu_item_id,
                    dish_name=dish_name,
                    quantity=line.quantity,
                    unit_price_paise=unit_price,
                    line_total_paise=line_total,
                    spice_preference=line.spice_preference,
                    special_instructions=line.special_instructions,
                )
            )

        return CartResponse(
            cart_id=cart.id,
            user_id=cart.user_id,
            restaurant_id=cart.restaurant_id,
            restaurant_name=restaurant_name,
            version=cart.version,
            items=serialized,
            subtotal_paise=subtotal,
            item_count=total_qty,
        )
