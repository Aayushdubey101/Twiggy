"""Shopping cart domain service supporting multi-restaurant carts and guardrails."""

from collections import OrderedDict
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.exceptions import NotFoundError
from twiggy.database.models.cart import Cart
from twiggy.database.models.cart_item import CartItem
from twiggy.database.models.user import User
from twiggy.database.repositories.cart_repository import CartRepository
from twiggy.database.repositories.menu_repository import MenuRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.modules.guardrails.engine import validate_item_for_user
from twiggy.schemas.cart import (
    AddToCartRequest,
    CartItemResponse,
    CartResponse,
    CartRestaurantGroup,
)


class CartService:
    """Manages user-isolated multi-restaurant carts with version bumping on every mutation."""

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
        validate_item_for_user(
            user=user,
            restaurant=restaurant,
            item=item,
            override_diet=payload.override_diet,
        )

        notes = payload.special_instructions
        if payload.override_diet:
            marker = "[DIET_OVERRIDE]"
            notes = f"{marker} {notes}".strip() if notes else marker

        cart = await self._carts.get_or_create_for_user(user.id)
        if cart.restaurant_id is None:
            cart.restaurant_id = restaurant.id

        existing = await self._carts.get_item(cart.id, item.id)
        if existing is not None:
            existing.quantity += payload.quantity
            existing.unit_price_paise = item.price_paise
            existing.restaurant_id = restaurant.id
            if payload.spice_preference is not None:
                existing.spice_preference = payload.spice_preference
            if notes is not None:
                existing.special_instructions = notes
        else:
            self._session.add(
                CartItem(
                    cart_id=cart.id,
                    menu_item_id=item.id,
                    restaurant_id=restaurant.id,
                    quantity=payload.quantity,
                    unit_price_paise=item.price_paise,
                    spice_preference=payload.spice_preference,
                    special_instructions=notes,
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
        else:
            first_rest_id = remaining[0].restaurant_id
            if first_rest_id is None:
                mi = await self._menus.get_by_id(remaining[0].menu_item_id)
                first_rest_id = mi.restaurant_id if mi is not None else None
            cart.restaurant_id = first_rest_id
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
        serialized: list[CartItemResponse] = []
        group_map: OrderedDict[UUID, CartRestaurantGroup] = OrderedDict()
        rest_cache: dict[UUID, tuple[str, str | None]] = {}
        subtotal = 0
        total_qty = 0

        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            dish_name = menu_item.name if menu_item is not None else "Unknown dish"
            unit_price = menu_item.price_paise if menu_item is not None else line.unit_price_paise
            rest_id = line.restaurant_id or (menu_item.restaurant_id if menu_item is not None else cart.restaurant_id)
            rest_name: str | None = None
            rest_city: str | None = None
            if rest_id is not None:
                if rest_id not in rest_cache:
                    rest_row = await self._restaurants.get_by_id(rest_id)
                    rest_cache[rest_id] = (
                        rest_row.name if rest_row is not None else "Selected Kitchen",
                        rest_row.city if rest_row is not None else None,
                    )
                rest_name, rest_city = rest_cache[rest_id]

            line_total = unit_price * line.quantity
            subtotal += line_total
            total_qty += line.quantity
            item_resp = CartItemResponse(
                id=line.id,
                menu_item_id=line.menu_item_id,
                restaurant_id=rest_id,
                restaurant_name=rest_name,
                restaurant_city=rest_city,
                dish_name=dish_name,
                quantity=line.quantity,
                unit_price_paise=unit_price,
                line_total_paise=line_total,
                spice_preference=line.spice_preference,
                special_instructions=line.special_instructions,
            )
            serialized.append(item_resp)

            if rest_id is not None:
                if rest_id not in group_map:
                    group_map[rest_id] = CartRestaurantGroup(
                        restaurant_id=rest_id,
                        restaurant_name=rest_name or "Selected Kitchen",
                        restaurant_city=rest_city,
                        items=[],
                        subtotal_paise=0,
                        item_count=0,
                    )
                grp = group_map[rest_id]
                grp.items.append(item_resp)
                grp.subtotal_paise += line_total
                grp.item_count += line.quantity

        groups = list(group_map.values())
        primary_rest_id = groups[0].restaurant_id if groups else cart.restaurant_id
        primary_rest_name = (
            groups[0].restaurant_name
            if len(groups) == 1
            else (f"{len(groups)} restaurants" if len(groups) > 1 else None)
        )

        return CartResponse(
            cart_id=cart.id,
            user_id=cart.user_id,
            restaurant_id=primary_rest_id,
            restaurant_name=primary_rest_name,
            version=cart.version,
            items=serialized,
            groups=groups,
            subtotal_paise=subtotal,
            item_count=total_qty,
        )
