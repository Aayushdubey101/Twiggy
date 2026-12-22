"""Add user lat/lng coordinates and restaurant popularity columns.

Revision ID: 006_coords_and_popularity
Revises: 005_payments_and_preferences
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "006_coords_and_popularity"
down_revision: str | None = "005_payments_and_preferences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("longitude", sa.Float(), nullable=True))

    op.add_column(
        "restaurants",
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "restaurants",
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "restaurants",
        sa.Column("is_famous", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_check_constraint(
        op.f("ck_restaurants_non_negative_view_count"),
        "restaurants",
        "view_count >= 0",
    )
    op.create_check_constraint(
        op.f("ck_restaurants_non_negative_review_count"),
        "restaurants",
        "review_count >= 0",
    )
    op.create_index(
        "ix_restaurants_city_popularity",
        "restaurants",
        ["city", "is_famous", "view_count"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_restaurants_city_popularity", table_name="restaurants")
    op.drop_constraint(
        op.f("ck_restaurants_non_negative_review_count"),
        "restaurants",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_restaurants_non_negative_view_count"),
        "restaurants",
        type_="check",
    )
    op.drop_column("restaurants", "is_famous")
    op.drop_column("restaurants", "review_count")
    op.drop_column("restaurants", "view_count")
    op.drop_column("users", "longitude")
    op.drop_column("users", "latitude")
