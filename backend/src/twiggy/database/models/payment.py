"""Payment channel ORM model kept strictly separate from LLM tool context."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Payment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Represents a payment record and link for an order (zero card/UPI data stored)."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="non_negative_amount"),
        CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'refunded')",
            name="valid_status",
        ),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    payment_link: Mapped[str] = mapped_column(String(500), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
