"""Pydantic schemas for order preview, placement, tracking, and cancellation."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from twiggy.schemas.cart import CartItemResponse


class OrderPreviewGroup(BaseModel):
    """Per-restaurant bill preview inside a multi-restaurant checkout."""

    restaurant_id: UUID
    restaurant_name: str
    restaurant_city: str | None = None
    items: list[CartItemResponse]
    subtotal_paise: int = Field(ge=0)
    delivery_fee_paise: int = Field(ge=0)
    tax_paise: int = Field(ge=0)
    total_paise: int = Field(ge=0)
    estimated_delivery_minutes: int = Field(ge=0)


class OrderPreviewResponse(BaseModel):
    """Preview payload containing calculated totals and single-use confirmation ID."""

    confirmation_id: str
    cart_id: UUID
    cart_version: int = Field(ge=1)
    restaurant_id: UUID
    restaurant_name: str
    restaurant_city: str | None = None
    default_delivery_address: str | None = None
    items: list[CartItemResponse]
    groups: list[OrderPreviewGroup] = Field(default_factory=list)
    subtotal_paise: int = Field(ge=0)
    delivery_fee_paise: int = Field(ge=0)
    tax_paise: int = Field(ge=0)
    total_paise: int = Field(ge=0)
    estimated_delivery_minutes: int = Field(ge=0)
    requires_high_value_approval: bool
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    """Payload required to place an order after explicit user approval."""

    confirmation_id: str = Field(min_length=8, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)
    delivery_address: str | None = Field(default=None, max_length=500)
    delivery_city: str | None = Field(default=None, max_length=120)
    high_value_approved: bool = False


class CancelOrderRequest(BaseModel):
    """Optional cancellation reason supplied by the user."""

    reason: str | None = Field(default=None, max_length=300)


class OrderItemResponse(BaseModel):
    """Immutable snapshot of a dish within a placed order."""

    id: UUID
    menu_item_id: UUID
    dish_name: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int
    spice_preference: str | None = None
    special_instructions: str | None = None


class OrderEventResponse(BaseModel):
    """Single lifecycle status transition entry."""

    from_status: str | None = None
    to_status: str
    source: str
    created_at: datetime


class OrderResponse(BaseModel):
    """Full order tracking payload."""

    id: UUID
    user_id: UUID
    restaurant_id: UUID
    restaurant_name: str | None = None
    checkout_group_id: UUID | None = None
    sibling_order_ids: list[UUID] = Field(default_factory=list)
    status: str
    subtotal_paise: int
    delivery_fee_paise: int
    tax_paise: int
    total_paise: int
    estimated_delivery_minutes: int
    estimated_delivery_at: datetime | None = None
    restaurant_lat: float | None = None
    restaurant_lng: float | None = None
    customer_lat: float | None = None
    customer_lng: float | None = None
    distance_km: float | None = None
    delivery_address: str | None = None
    cancellation_reason: str | None = None
    items: list[OrderItemResponse] = Field(default_factory=list)
    events: list[OrderEventResponse] = Field(default_factory=list)
    created_at: datetime
