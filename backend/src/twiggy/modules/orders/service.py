"""Order domain service enforcing preview, confirmation safety, and atomic placement."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.config import get_settings
from twiggy.core.enums import OrderStatus, OutboxStatus
from twiggy.core.exceptions import ConflictError, GuardrailViolationError, NotFoundError
from twiggy.database.models.order import Order
from twiggy.database.models.order_event import OrderEvent
from twiggy.database.models.order_item import OrderItem
from twiggy.database.models.outbox_event import OutboxEvent
from twiggy.database.models.user import User
from twiggy.database.repositories.cart_repository import CartRepository
from twiggy.database.repositories.confirmation_repository import ConfirmationRepository
from twiggy.database.repositories.menu_repository import MenuRepository
from twiggy.database.repositories.order_repository import OrderRepository
from twiggy.database.repositories.restaurant_repository import RestaurantRepository
from twiggy.database.repositories.user_repository import UserRepository
from twiggy.modules.confirmation.service import ConfirmationService
from twiggy.modules.guardrails.engine import (
    validate_item_for_user,
    validate_order_total_for_user,
)
from twiggy.modules.location.distance_calculator import (
    haversine_km,
    resolve_kitchen_point,
    resolve_point,
)
from twiggy.modules.orders.status_manager import can_cancel_order
from twiggy.modules.search.eta_calculator import estimate_delivery_minutes
from twiggy.schemas.cart import CartItemResponse
from twiggy.schemas.order import (
    OrderEventResponse,
    OrderItemResponse,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)

DELIVERY_FEE_PAISE = 3500
TAX_RATE_BPS = 500  # 5% GST in basis points


def validate_order_city_match(
    *,
    user_city: str | None,
    restaurant_city: str | None,
    restaurant_name: str,
) -> None:
    """Ensure delivery orders stay strictly within the user's selected city."""
    u_city = (user_city or "").strip()
    r_city = (restaurant_city or "").strip()
    if u_city and r_city and u_city.lower() != r_city.lower():
        raise GuardrailViolationError(
            f"Delivery is only available within your selected city ({u_city}). "
            f"'{restaurant_name}' is in {r_city}. "
            f"Switch your location to {r_city} to order from this restaurant.",
            code="city_mismatch",
        )


def calculate_totals(subtotal_paise: int) -> tuple[int, int, int]:
    """Compute (delivery_fee_paise, tax_paise, total_paise) using integer arithmetic."""
    delivery_fee = DELIVERY_FEE_PAISE if subtotal_paise > 0 else 0
    tax = (subtotal_paise * TAX_RATE_BPS) // 10000
    total = subtotal_paise + delivery_fee + tax
    return delivery_fee, tax, total


class OrderService:
    """Handles order preview, safe placement, tracking, and cancellation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._carts = CartRepository(session)
        self._menus = MenuRepository(session)
        self._restaurants = RestaurantRepository(session)
        self._orders = OrderRepository(session)
        self._confirmations = ConfirmationRepository(session)
        self._confirmation_service = ConfirmationService(session)

    async def preview_order(self, user: User) -> OrderPreviewResponse:
        cart = await self._carts.get_or_create_for_user(user.id)
        items = await self._carts.list_items(cart.id)
        if not items or cart.restaurant_id is None:
            raise ConflictError("Your cart is empty", code="empty_cart")

        restaurant = await self._restaurants.get_by_id(cart.restaurant_id)
        if restaurant is None:
            raise NotFoundError("Restaurant not found")
        # Allow previewing cross-city orders (e.g. ordering for a friend in another city).
        # Final city match is enforced in place_order against delivery_city or user.city.

        preview_items: list[CartItemResponse] = []
        subtotal = 0
        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            if menu_item is None:
                raise NotFoundError("A dish in your cart no longer exists")
            validate_item_for_user(user=user, restaurant=restaurant, item=menu_item)
            line_total = menu_item.price_paise * line.quantity
            subtotal += line_total
            preview_items.append(
                CartItemResponse(
                    id=line.id,
                    menu_item_id=menu_item.id,
                    dish_name=menu_item.name,
                    quantity=line.quantity,
                    unit_price_paise=menu_item.price_paise,
                    line_total_paise=line_total,
                    spice_preference=line.spice_preference,
                    special_instructions=line.special_instructions,
                )
            )

        delivery_fee, tax, total = calculate_totals(subtotal)
        needs_high_value = validate_order_total_for_user(user=user, total_paise=total)

        confirmation = await self._confirmation_service.issue_confirmation(
            user_id=user.id,
            cart_id=cart.id,
            cart_version=cart.version,
            total_paise=total,
            requires_high_value_approval=needs_high_value,
        )
        await self._session.commit()

        eta = estimate_delivery_minutes(prep_time_minutes=restaurant.avg_prep_time_minutes)
        return OrderPreviewResponse(
            confirmation_id=confirmation.confirmation_id,
            cart_id=cart.id,
            cart_version=cart.version,
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            restaurant_city=restaurant.city,
            default_delivery_address=user.address,
            items=preview_items,
            subtotal_paise=subtotal,
            delivery_fee_paise=delivery_fee,
            tax_paise=tax,
            total_paise=total,
            estimated_delivery_minutes=eta,
            requires_high_value_approval=needs_high_value,
            expires_at=confirmation.expires_at,
        )

    async def place_order(self, user: User, payload: PlaceOrderRequest) -> OrderResponse:
        if payload.idempotency_key:
            existing_order = await self._orders.get_by_idempotency_key(payload.idempotency_key)
            if existing_order is not None and existing_order.user_id == user.id:
                return await self._serialize_order(existing_order)

        cart = await self._carts.get_or_create_for_user(user.id)
        items = await self._carts.list_items(cart.id)
        if not items or cart.restaurant_id is None:
            raise ConflictError("Your cart is empty", code="empty_cart")

        now = datetime.now(UTC)
        consumed = await self._confirmations.consume_atomically(
            confirmation_id=payload.confirmation_id,
            user_id=user.id,
            cart_version=cart.version,
            now=now,
        )
        if consumed is None:
            raise ConflictError(
                "Invalid, expired, reused, or stale confirmation ID. "
                "Please preview your order again.",
                code="invalid_confirmation",
            )

        if consumed.requires_high_value_approval and not payload.high_value_approved:
            await self._session.rollback()
            raise GuardrailViolationError(
                "Orders above ₹2,000 require explicit high-value approval.",
                code="high_value_approval_required",
            )

        restaurant = await self._restaurants.get_by_id(cart.restaurant_id)
        if restaurant is None:
            await self._session.rollback()
            raise NotFoundError("Restaurant not found")
        target_city = (payload.delivery_city or "").strip() or user.city
        validate_order_city_match(
            user_city=target_city,
            restaurant_city=restaurant.city,
            restaurant_name=restaurant.name,
        )

        snapshot_items: list[tuple[UUID, str, int, int, str | None, str | None]] = []
        subtotal = 0
        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            if menu_item is None:
                await self._session.rollback()
                raise NotFoundError("A dish in your cart no longer exists")
            validate_item_for_user(user=user, restaurant=restaurant, item=menu_item)
            subtotal += menu_item.price_paise * line.quantity
            snapshot_items.append(
                (
                    menu_item.id,
                    menu_item.name,
                    line.quantity,
                    menu_item.price_paise,
                    line.spice_preference,
                    line.special_instructions,
                )
            )

        delivery_fee, tax, total = calculate_totals(subtotal)
        expected_total_paise = consumed.total_paise
        if total != expected_total_paise:
            await self._session.rollback()
            raise ConflictError(
                f"Price changed from ₹{expected_total_paise / 100:.2f} to "
                f"₹{total / 100:.2f}. Please preview your order again before confirming.",
                code="price_changed",
            )
        validate_order_total_for_user(user=user, total_paise=total)

        eta = estimate_delivery_minutes(prep_time_minutes=restaurant.avg_prep_time_minutes)
        order = Order(
            user_id=user.id,
            restaurant_id=restaurant.id,
            confirmation_id=payload.confirmation_id,
            idempotency_key=payload.idempotency_key,
            status=OrderStatus.PLACED.value,
            subtotal_paise=subtotal,
            delivery_fee_paise=delivery_fee,
            tax_paise=tax,
            total_paise=total,
            estimated_delivery_minutes=eta,
            delivery_address=payload.delivery_address or user.address,
            cancellation_reason=None,
        )
        await self._orders.add(order)

        for menu_item_id, dish_name, qty, unit_price, spice, notes in snapshot_items:
            self._session.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=menu_item_id,
                    dish_name=dish_name,
                    quantity=qty,
                    unit_price_paise=unit_price,
                    line_total_paise=unit_price * qty,
                    spice_preference=spice,
                    special_instructions=notes,
                )
            )

        # Auto-learn user preferences from placed orders (deduped, bounded).
        existing_favs = list(user.favourite_dishes or [])
        for _, dish_name, _, _, _, _ in snapshot_items:
            if dish_name not in existing_favs:
                existing_favs.insert(0, dish_name)
        user.favourite_dishes = existing_favs[:15]
        existing_rests = list(user.usual_restaurants or [])
        if restaurant.name not in existing_rests:
            existing_rests.insert(0, restaurant.name)
        user.usual_restaurants = existing_rests[:10]

        self._session.add(
            OrderEvent(
                order_id=order.id,
                from_status=None,
                to_status=OrderStatus.PLACED.value,
                source="commerce_api",
                metadata_json={},
            )
        )

        topic_prefix = get_settings().kafka_topic_prefix
        self._session.add(
            OutboxEvent(
                topic=f"{topic_prefix}order.events",
                event_type="ORDER_PLACED",
                aggregate_type="order",
                aggregate_id=str(order.id),
                payload={
                    "order_id": str(order.id),
                    "user_id": str(user.id),
                    "restaurant_id": str(restaurant.id),
                    "total_paise": total,
                    "estimated_delivery_minutes": eta,
                    "status": OrderStatus.PLACED.value,
                },
                status=OutboxStatus.PENDING.value,
            )
        )

        await self._carts.clear_items(cart.id)
        cart.restaurant_id = None
        cart.version += 1

        await self._session.commit()
        await self._session.refresh(order)
        return await self._serialize_order(order)

    async def get_order(self, user: User, order_id: UUID) -> OrderResponse:
        order = await self._orders.get_by_id_for_user(order_id, user.id)
        if order is None:
            raise NotFoundError("Order not found")
        return await self._serialize_order(order)

    async def list_orders(
        self,
        user: User,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[OrderResponse]:
        orders = await self._orders.list_for_user(user.id, limit=limit, offset=offset)
        return [await self._serialize_order(order) for order in orders]

    async def cancel_order(
        self,
        user: User,
        order_id: UUID,
        *,
        reason: str | None = None,
    ) -> OrderResponse:
        order = await self._orders.get_by_id_for_user(order_id, user.id)
        if order is None:
            raise NotFoundError("Order not found")
        if not can_cancel_order(order.status):
            raise ConflictError(
                f"Order in status '{order.status}' can no longer be cancelled.",
                code="cancellation_not_allowed",
            )

        previous_status = order.status
        order.status = OrderStatus.CANCELLED.value
        order.cancellation_reason = reason

        self._session.add(
            OrderEvent(
                order_id=order.id,
                from_status=previous_status,
                to_status=OrderStatus.CANCELLED.value,
                source="user",
                metadata_json={"reason": reason} if reason else {},
            )
        )

        topic_prefix = get_settings().kafka_topic_prefix
        self._session.add(
            OutboxEvent(
                topic=f"{topic_prefix}order.events",
                event_type="ORDER_CANCELLED",
                aggregate_type="order",
                aggregate_id=str(order.id),
                payload={
                    "order_id": str(order.id),
                    "user_id": str(user.id),
                    "status": OrderStatus.CANCELLED.value,
                    "reason": reason,
                },
                status=OutboxStatus.PENDING.value,
            )
        )

        await self._session.commit()
        await self._session.refresh(order)
        return await self._serialize_order(order)

    async def _serialize_order(self, order: Order) -> OrderResponse:
        items = await self._orders.list_items(order.id)
        events = await self._orders.list_events(order.id)
        restaurant = await self._restaurants.get_by_id(order.restaurant_id)
        user_row = await UserRepository(self._session).get_by_id(order.user_id)

        city = (restaurant.city if restaurant else None) or (
            user_row.city if user_row else "Prayagraj"
        )
        # Anchor the delivery map strictly to the order's restaurant city so
        # legacy cross-city orders never draw a route between two different cities.
        cust_lat, cust_lng = resolve_point(
            city,
            order.delivery_address or (user_row.address if user_row else None),
        )
        rest_lat, rest_lng = resolve_kitchen_point(
            cust_lat,
            cust_lng,
            order.estimated_delivery_minutes,
            seed=f"{order.id}:{order.restaurant_id}",
        )
        distance_km = haversine_km(rest_lat, rest_lng, cust_lat, cust_lng)
        eta_at = order.created_at + timedelta(minutes=order.estimated_delivery_minutes)

        return OrderResponse(
            id=order.id,
            user_id=order.user_id,
            restaurant_id=order.restaurant_id,
            restaurant_name=restaurant.name if restaurant else None,
            status=order.status,
            subtotal_paise=order.subtotal_paise,
            delivery_fee_paise=order.delivery_fee_paise,
            tax_paise=order.tax_paise,
            total_paise=order.total_paise,
            estimated_delivery_minutes=order.estimated_delivery_minutes,
            estimated_delivery_at=eta_at,
            restaurant_lat=rest_lat,
            restaurant_lng=rest_lng,
            customer_lat=cust_lat,
            customer_lng=cust_lng,
            distance_km=distance_km,
            delivery_address=order.delivery_address,
            cancellation_reason=order.cancellation_reason,
            items=[
                OrderItemResponse(
                    id=item.id,
                    menu_item_id=item.menu_item_id,
                    dish_name=item.dish_name,
                    quantity=item.quantity,
                    unit_price_paise=item.unit_price_paise,
                    line_total_paise=item.line_total_paise,
                    spice_preference=item.spice_preference,
                    special_instructions=item.special_instructions,
                )
                for item in items
            ],
            events=[
                OrderEventResponse(
                    from_status=event.from_status,
                    to_status=event.to_status,
                    source=event.source,
                    created_at=event.created_at,
                )
                for event in events
            ],
            created_at=order.created_at,
        )
