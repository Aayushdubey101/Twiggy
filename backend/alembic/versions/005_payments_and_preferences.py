"""Add payments table and user preference memory columns.

Revision ID: 005_payments_and_preferences
Revises: 004_soft_delete_and_audit
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005_payments_and_preferences"
down_revision: str | None = "004_soft_delete_and_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("payment_link", sa.String(length=500), nullable=False),
        sa.Column("provider_ref", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("amount_paise >= 0", name=op.f("ck_payments_non_negative_amount")),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'refunded')",
            name=op.f("ck_payments_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_payments_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_payments_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("order_id", name=op.f("uq_payments_order_id")),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"], unique=True)
    op.create_index("ix_payments_user_id", "payments", ["user_id"], unique=False)

    # Personalization / preference memory columns on users (additive & nullable/defaulted)
    op.add_column(
        "users",
        sa.Column("favourite_dishes", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "users",
        sa.Column("usual_restaurants", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column("users", sa.Column("preferred_spice_level", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "preferred_spice_level")
    op.drop_column("users", "usual_restaurants")
    op.drop_column("users", "favourite_dishes")
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_index("ix_payments_order_id", table_name="payments")
    op.drop_table("payments")
