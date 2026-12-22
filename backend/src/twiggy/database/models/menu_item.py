"""Menu item (dish) catalog ORM model."""

from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.core.enums import DietType
from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MenuItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Represents a single dish belonging to a restaurant."""

    __tablename__ = "menu_items"
    __table_args__ = (
        CheckConstraint("price_paise >= 0", name="non_negative_price"),
        CheckConstraint("prep_time_minutes >= 0", name="non_negative_prep_time"),
        CheckConstraint(
            "diet_type IN ('veg', 'jain', 'eggetarian', 'nonveg')",
            name="valid_diet_type",
        ),
        CheckConstraint(
            "spice_level_int IS NULL OR (spice_level_int >= 0 AND spice_level_int <= 5)",
            name="valid_spice_level_int",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="valid_rating",
        ),
        Index("ix_menu_items_restaurant_available", "restaurant_id", "is_available"),
        Index("ix_menu_items_diet_available", "diet_type", "is_available"),
        Index("ix_menu_items_data_source", "data_source"),
    )

    external_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    restaurant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    diet_type: Mapped[str] = mapped_column(String(20), nullable=False, default=DietType.VEG.value)
    is_jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    spice_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    spice_level_int: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    # NULL means allergen data is unknown and must NOT be treated as safe.
    allergens: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    image_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    image_attribution: Mapped[str | None] = mapped_column(String(300), nullable=True)
    data_source: Mapped[str] = mapped_column(String(60), nullable=False, default="dev_seed")
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="estimated"
    )
