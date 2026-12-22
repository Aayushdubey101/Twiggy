"""Restaurant catalog ORM model."""

from sqlalchemy import Boolean, CheckConstraint, Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Restaurant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Represents a restaurant imported from the Twiggy catalog dataset."""

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="valid_rating"),
        CheckConstraint("avg_prep_time_minutes >= 0", name="non_negative_prep_time"),
        CheckConstraint("price_for_two_paise >= 0", name="non_negative_price_for_two"),
        CheckConstraint("view_count >= 0", name="non_negative_view_count"),
        CheckConstraint("review_count >= 0", name="non_negative_review_count"),
        CheckConstraint(
            "price_band IS NULL OR (price_band >= 1 AND price_band <= 4)",
            name="valid_price_band",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'closed', 'deleted')",
            name="valid_status",
        ),
        Index("ix_restaurants_city_is_open", "city", "is_open"),
        Index("ix_restaurants_city_rating", "city", "rating"),
        Index("ix_restaurants_city_popularity", "city", "is_famous", "view_count"),
        Index("ix_restaurants_cuisines_gin", "cuisines", postgresql_using="gin"),
        Index("ix_restaurants_data_source", "data_source"),
        Index("ix_restaurants_status", "status"),
    )

    external_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cuisines: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    area: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_famous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    avg_prep_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    price_for_two_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_band: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_veg_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    opens_at: Mapped[str | None] = mapped_column(String(16), nullable=True)
    closes_at: Mapped[str | None] = mapped_column(String(16), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    image_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    image_attribution: Mapped[str | None] = mapped_column(String(300), nullable=True)
    data_source: Mapped[str] = mapped_column(String(60), nullable=False, default="dev_seed")
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="estimated"
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    catalog_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
