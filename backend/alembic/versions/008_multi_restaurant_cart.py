"""Allow multi-restaurant cart items and grouped checkout orders.

Revision ID: 008_multi_restaurant_cart
Revises: 007_genie_messages
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "008_multi_restaurant_cart"
down_revision: str | None = "007_genie_messages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cart_items",
        sa.Column("restaurant_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_cart_items_restaurant_id_restaurants"),
        "cart_items",
        "restaurants",
        ["restaurant_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_cart_items_restaurant_id",
        "cart_items",
        ["restaurant_id"],
        unique=False,
    )
    # Backfill existing cart items from parent cart or menu item.
    op.execute(
        """
        UPDATE cart_items ci
        SET restaurant_id = mi.restaurant_id
        FROM menu_items mi
        WHERE mi.id = ci.menu_item_id AND ci.restaurant_id IS NULL
        """
    )

    op.add_column(
        "orders",
        sa.Column("checkout_group_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_orders_checkout_group_id",
        "orders",
        ["checkout_group_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_orders_checkout_group_id", table_name="orders")
    op.drop_column("orders", "checkout_group_id")

    op.drop_index("ix_cart_items_restaurant_id", table_name="cart_items")
    op.drop_constraint(
        op.f("fk_cart_items_restaurant_id_restaurants"),
        "cart_items",
        type_="foreignkey",
    )
    op.drop_column("cart_items", "restaurant_id")
