"""Pydantic schemas for shopping cart operations."""

from uuid import UUID

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    """Payload to add a dish to the authenticated user's cart."""

    menu_item_id: UUID
    quantity: int = Field(default=1, ge=1, le=20)
    spice_preference: str | None = Field(default=None, max_length=20)
    special_instructions: str | None = Field(default=None, max_length=300)
    override_diet: bool = False


class UpdateCartItemRequest(BaseModel):
    """Payload to change item quantity inside the cart."""

    quantity: int = Field(ge=1, le=20)


class CartItemResponse(BaseModel):
    """Serialized cart line item."""

    id: UUID
    menu_item_id: UUID
    restaurant_id: UUID | None = None
    restaurant_name: str | None = None
    restaurant_city: str | None = None
    dish_name: str
    quantity: int = Field(ge=1)
    unit_price_paise: int = Field(ge=0)
    line_total_paise: int = Field(ge=0)
    spice_preference: str | None = None
    special_instructions: str | None = None


class CartRestaurantGroup(BaseModel):
    """Per-restaurant breakdown inside a multi-restaurant cart."""

    restaurant_id: UUID
    restaurant_name: str
    restaurant_city: str | None = None
    items: list[CartItemResponse] = Field(default_factory=list)
    subtotal_paise: int = Field(ge=0)
    item_count: int = Field(ge=0)


class CartResponse(BaseModel):
    """Full cart state for the authenticated user."""

    cart_id: UUID
    user_id: UUID
    restaurant_id: UUID | None = None
    restaurant_name: str | None = None
    version: int = Field(ge=1)
    items: list[CartItemResponse] = Field(default_factory=list)
    groups: list[CartRestaurantGroup] = Field(default_factory=list)
    subtotal_paise: int = Field(ge=0)
    item_count: int = Field(ge=0)
