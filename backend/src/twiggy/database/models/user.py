"""User account and preference profile ORM model."""

from sqlalchemy import Boolean, CheckConstraint, Float, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.core.enums import DietType
from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores authenticated user accounts, eval profiles, and dietary preferences."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'jain', 'eggetarian', 'nonveg')",
            name="valid_diet",
        ),
        CheckConstraint("budget_paise >= 0", name="non_negative_budget"),
    )

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_eval_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    diet: Mapped[str] = mapped_column(String(20), nullable=False, default=DietType.VEG.value)
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Prayagraj", index=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    budget_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=50000)
    favourite_dishes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    usual_restaurants: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    preferred_spice_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
