"""Order status history ORM model."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class OrderEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Records every lifecycle transition for an order."""

    __tablename__ = "order_events"
    __table_args__ = (Index("ix_order_events_order_created_at", "order_id", "created_at"),)

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="system")
    metadata_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
