"""Persistent conversation message ORM model for Twiggy Genie."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from twiggy.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class GenieMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores user and assistant turns so Genie context survives restarts."""

    __tablename__ = "genie_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="valid_genie_role"),
        Index(
            "ix_genie_messages_user_conv_created",
            "user_id",
            "conversation_id",
            "created_at",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
