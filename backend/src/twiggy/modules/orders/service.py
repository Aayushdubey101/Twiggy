"""Order domain service enforcing preview, confirmation safety, and atomic placement."""

from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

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
    OrderPreviewGroup,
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
        if not items:
            raise ConflictError("Your cart is empty", code="empty_cart")

        # Group cart items by restaurant so multi-restaurant checkouts calculate
        # separate delivery fees, taxes, and ETAs per kitchen.
        grouped_lines: OrderedDict[UUID, list[tuple[object, object, object]]] = OrderedDict()
        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            if menu_item is None:
                raise NotFoundError("A dish in your cart no longer exists")
            rest_id = line.restaurant_id or menu_item.restaurant_id
            restaurant = await self._restaurants.get_by_id(rest_id)
            if restaurant is None:
                raise NotFoundError("Restaurant not found")
            validate_item_for_user(
                user=user,
                restaurant=restaurant,
                item=menu_item,
                override_diet="[DIET_OVERRIDE]" in (line.special_instructions or ""),
            )
            grouped_lines.setdefault(rest_id, []).append((line, menu_item, restaurant))

        preview_items: list[CartItemResponse] = []
        preview_groups: list[OrderPreviewGroup] = []
        grand_subtotal = 0
        grand_delivery = 0
        grand_tax = 0
        grand_total = 0
        max_eta = 0

        for rest_id, entries in grouped_lines.items():
            rest_obj = entries[0][2]
            grp_items: list[CartItemResponse] = []
            grp_subtotal = 0
            for line, menu_item, _ in entries:
                line_total = menu_item.price_paise * line.quantity
                grp_subtotal += line_total
                item_resp = CartItemResponse(
                    id=line.id,
                    menu_item_id=menu_item.id,
                    restaurant_id=rest_obj.id,
                    restaurant_name=rest_obj.name,
                    restaurant_city=rest_obj.city,
                    dish_name=menu_item.name,
                    quantity=line.quantity,
                    unit_price_paise=menu_item.price_paise,
                    line_total_paise=line_total,
                    spice_preference=line.spice_preference,
                    special_instructions=line.special_instructions,
                )
                grp_items.append(item_resp)
                preview_items.append(item_resp)

            g_deliv, g_tax, g_total = calculate_totals(grp_subtotal)
            g_eta = estimate_delivery_minutes(
                prep_time_minutes=rest_obj.avg_prep_time_minutes,
                restaurant_lat=rest_obj.latitude,
                restaurant_lon=rest_obj.longitude,
                user_lat=user.latitude,
                user_lon=user.longitude,
            )
            grand_subtotal += grp_subtotal
            grand_delivery += g_deliv
            grand_tax += g_tax
            grand_total += g_total
            max_eta = max(max_eta, g_eta)
            preview_groups.append(
                OrderPreviewGroup(
                    restaurant_id=rest_obj.id,
                    restaurant_name=rest_obj.name,
                    restaurant_city=rest_obj.city,
                    items=grp_items,
                    subtotal_paise=grp_subtotal,
                    delivery_fee_paise=g_deliv,
                    tax_paise=g_tax,
                    total_paise=g_total,
                    estimated_delivery_minutes=g_eta,
                )
            )

        needs_high_value = validate_order_total_for_user(user=user, total_paise=grand_total)
        confirmation = await self._confirmation_service.issue_confirmation(
            user_id=user.id,
            cart_id=cart.id,
            cart_version=cart.version,
            total_paise=grand_total,
            requires_high_value_approval=needs_high_value,
        )
        await self._session.commit()

        primary_group = preview_groups[0]
        display_name = (
            primary_group.restaurant_name
            if len(preview_groups) == 1
            else f"{len(preview_groups)} restaurants"
        )
        return OrderPreviewResponse(
            confirmation_id=confirmation.confirmation_id,
            cart_id=cart.id,
            cart_version=cart.version,
            restaurant_id=primary_group.restaurant_id,
            restaurant_name=display_name,
            restaurant_city=primary_group.restaurant_city if len(preview_groups) == 1 else None,
            default_delivery_address=user.address,
            items=preview_items,
            groups=preview_groups,
            subtotal_paise=grand_subtotal,
            delivery_fee_paise=grand_delivery,
            tax_paise=grand_tax,
            total_paise=grand_total,
            estimated_delivery_minutes=max_eta,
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
        if not items:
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

        grouped_lines: OrderedDict[UUID, list[tuple[object, object, object]]] = OrderedDict()
        for line in items:
            menu_item = await self._menus.get_by_id(line.menu_item_id)
            if menu_item is None:
                await self._session.rollback()
                raise NotFoundError("A dish in your cart no longer exists")
            rest_id = line.restaurant_id or menu_item.restaurant_id
            restaurant = await self._restaurants.get_by_id(rest_id)
            if restaurant is None:
                await self._session.rollback()
                raise NotFoundError("Restaurant not found")
            validate_item_for_user(
                user=user,
                restaurant=restaurant,
                item=menu_item,
                override_diet="[DIET_OVERRIDE]" in (line.special_instructions or ""),
            )
            grouped_lines.setdefault(rest_id, []).append((line, menu_item, restaurant))

        is_multi = len(grouped_lines) > 1
        target_city = (payload.delivery_city or "").strip() or user.city
        if not is_multi:
            only_rest = next(iter(grouped_lines.values()))[0][2]
            validate_order_city_match(
                user_city=target_city,
                restaurant_city=only_rest.city,
                restaurant_name=only_rest.name,
            )

        prepared_groups = []
        grand_total = 0
        for rest_id, entries in grouped_lines.items():
            rest_obj = entries[0][2]
            snap: list[tuple[UUID, str, int, int, str | None, str | None]] = []
            grp_subtotal = 0
            for line, menu_item, _ in entries:
                grp_subtotal += menu_item.price_paise * line.quantity
                snap.append(
                    (
                        menu_item.id,
                        menu_item.name,
                        line.quantity,
                        menu_item.price_paise,
                        line.spice_preference,
                        line.special_instructions,
                    )
                )
            g_deliv, g_tax, g_total = calculate_totals(grp_subtotal)
            grand_total += g_total
            prepared_groups.append((rest_obj, snap, grp_subtotal, g_deliv, g_tax, g_total))

        expected_total_paise = consumed.total_paise
        if grand_total != expected_total_paise:
            await self._session.rollback()
            raise ConflictError(
                f"Price changed from ₹{expected_total_paise / 100:.2f} to "
                f"₹{grand_total / 100:.2f}. Please preview your order again before confirming.",
                code="price_changed",
            )
        validate_order_total_for_user(user=user, total_paise=grand_total)

        group_uuid = uuid4() if is_multi else None
        topic_prefix = get_settings().kafka_topic_prefix
        existing_favs = list(user.favourite_dishes or [])
        existing_rests = list(user.usual_restaurants or [])
        created_orders: list[Order] = []

        for idx, (rest_obj, snap, grp_subtotal, g_deliv, g_tax, g_total) in enumerate(prepared_groups):
            eta = estimate_delivery_minutes(
                prep_time_minutes=rest_obj.avg_prep_time_minutes,
                restaurant_lat=rest_obj.latitude,
                restaurant_lon=rest_obj.longitude,
                user_lat=user.latitude,
                user_lon=user.longitude,
            )
            conf_key = payload.confirmation_id if idx == 0 else f"{payload.confirmation_id}-{idx + 1}"
            idem_key = (
                (payload.idempotency_key if idx == 0 else f"{payload.idempotency_key}-{idx + 1}")
                if payload.idempotency_key
                else None
            )
            order = Order(
                user_id=user.id,
                restaurant_id=rest_obj.id,
                checkout_group_id=group_uuid,
                confirmation_id=conf_key,
                idempotency_key=idem_key,
                status=OrderStatus.PLACED.value,
                subtotal_paise=grp_subtotal,
                delivery_fee_paise=g_deliv,
                tax_paise=g_tax,
                total_paise=g_total,
                estimated_delivery_minutes=eta,
                delivery_address=payload.delivery_address or user.address,
                cancellation_reason=None,
            )
            await self._orders.add(order)
            created_orders.append(order)

            for menu_item_id, dish_name, qty, unit_price, spice, notes in snap:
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
                if dish_name not in existing_favs:
                    existing_favs.insert(0, dish_name)
            if rest_obj.name not in existing_rests:
                existing_rests.insert(0, rest_obj.name)

            self._session.add(
                OrderEvent(
                    order_id=order.id,
                    from_status=None,
                    to_status=OrderStatus.PLACED.value,
                    source="commerce_api",
                    metadata_json={"checkout_group_id": str(group_uuid)} if group_uuid else {},
                )
            )
            self._session.add(
                OutboxEvent(
                    topic=f"{topic_prefix}order.events",
                    event_type="ORDER_PLACED",
                    aggregate_type="order",
                    aggregate_id=str(order.id),
                    payload={
                        "order_id": str(order.id),
                        "user_id": str(user.id),
                        "restaurant_id": str(rest_obj.id),
                        "checkout_group_id": str(group_uuid) if group_uuid else None,
                        "total_paise": g_total,
                        "estimated_delivery_minutes": eta,
                        "status": OrderStatus.PLACED.value,
                    },
                    status=OutboxStatus.PENDING.value,
                )
            )

        user.favourite_dishes = existing_favs[:15]
        user.usual_restaurants = existing_rests[:10]

        await self._carts.clear_items(cart.id)
        cart.restaurant_id = None
        cart.version += 1

        await self._session.commit()
        for o in created_orders:
            await self._session.refresh(o)
        primary_resp = await self._serialize_order(created_orders[0])
        primary_resp.sibling_order_ids = [o.id for o in created_orders]
        return primary_resp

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
            checkout_group_id=order.checkout_group_id,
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
