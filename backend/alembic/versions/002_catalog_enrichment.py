"""Additive catalog enrichment fields and scalability indexes.

Revision ID: 002_catalog_enrichment
Revises: 001_initial_schema
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "002_catalog_enrichment"
down_revision: str | None = "001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- Restaurants: additive columns ---
    op.add_column("restaurants", sa.Column("price_band", sa.Integer(), nullable=True))
    op.add_column("restaurants", sa.Column("image_url", sa.String(length=500), nullable=True))
    op.add_column("restaurants", sa.Column("image_source", sa.String(length=80), nullable=True))
    op.add_column(
        "restaurants", sa.Column("image_attribution", sa.String(length=300), nullable=True)
    )
    op.add_column(
        "restaurants",
        sa.Column(
            "data_source",
            sa.String(length=60),
            nullable=False,
            server_default="dev_seed",
        ),
    )
    op.add_column(
        "restaurants",
        sa.Column(
            "verification_status",
            sa.String(length=40),
            nullable=False,
            server_default="estimated",
        ),
    )
    op.create_check_constraint(
        op.f("ck_restaurants_valid_price_band"),
        "restaurants",
        "price_band IS NULL OR (price_band >= 1 AND price_band <= 4)",
    )
    op.create_index("ix_restaurants_city_rating", "restaurants", ["city", "rating"], unique=False)
    op.create_index(
        "ix_restaurants_cuisines_gin",
        "restaurants",
        ["cuisines"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index("ix_restaurants_data_source", "restaurants", ["data_source"], unique=False)

    # --- Menu Items: additive columns ---
    op.add_column("menu_items", sa.Column("spice_level_int", sa.Integer(), nullable=True))
    op.add_column("menu_items", sa.Column("rating", sa.Float(), nullable=True))
    op.add_column("menu_items", sa.Column("image_url", sa.String(length=500), nullable=True))
    op.add_column("menu_items", sa.Column("image_source", sa.String(length=80), nullable=True))
    op.add_column(
        "menu_items", sa.Column("image_attribution", sa.String(length=300), nullable=True)
    )
    op.add_column(
        "menu_items",
        sa.Column(
            "data_source",
            sa.String(length=60),
            nullable=False,
            server_default="dev_seed",
        ),
    )
    op.add_column(
        "menu_items",
        sa.Column(
            "verification_status",
            sa.String(length=40),
            nullable=False,
            server_default="estimated",
        ),
    )
    op.create_check_constraint(
        op.f("ck_menu_items_valid_spice_level_int"),
        "menu_items",
        "spice_level_int IS NULL OR (spice_level_int >= 0 AND spice_level_int <= 5)",
    )
    op.create_check_constraint(
        op.f("ck_menu_items_valid_rating"),
        "menu_items",
        "rating IS NULL OR (rating >= 0 AND rating <= 5)",
    )
    op.create_index(
        "ix_menu_items_diet_available", "menu_items", ["diet_type", "is_available"], unique=False
    )
    op.create_index("ix_menu_items_data_source", "menu_items", ["data_source"], unique=False)

    # Backfill price_band and spice_level_int on existing dev_seed rows safely.
    op.execute(
        """
        UPDATE restaurants
        SET price_band = CASE
            WHEN price_for_two_paise <= 30000 THEN 1
            WHEN price_for_two_paise <= 60000 THEN 2
            WHEN price_for_two_paise <= 120000 THEN 3
            ELSE 4
        END
        WHERE price_band IS NULL AND price_for_two_paise > 0
        """
    )
    op.execute(
        """
        UPDATE menu_items
        SET spice_level_int = CASE LOWER(COALESCE(spice_level, ''))
            WHEN 'mild' THEN 1
            WHEN 'medium' THEN 3
            WHEN 'hot' THEN 5
            ELSE NULL
        END
        WHERE spice_level_int IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_menu_items_data_source", table_name="menu_items")
    op.drop_index("ix_menu_items_diet_available", table_name="menu_items")
    op.drop_constraint(op.f("ck_menu_items_valid_rating"), "menu_items", type_="check")
    op.drop_constraint(op.f("ck_menu_items_valid_spice_level_int"), "menu_items", type_="check")
    op.drop_column("menu_items", "verification_status")
    op.drop_column("menu_items", "data_source")
    op.drop_column("menu_items", "image_attribution")
    op.drop_column("menu_items", "image_source")
    op.drop_column("menu_items", "image_url")
    op.drop_column("menu_items", "rating")
    op.drop_column("menu_items", "spice_level_int")

    op.drop_index("ix_restaurants_data_source", table_name="restaurants")
    op.drop_index("ix_restaurants_cuisines_gin", table_name="restaurants")
    op.drop_index("ix_restaurants_city_rating", table_name="restaurants")
    op.drop_constraint(op.f("ck_restaurants_valid_price_band"), "restaurants", type_="check")
    op.drop_column("restaurants", "verification_status")
    op.drop_column("restaurants", "data_source")
    op.drop_column("restaurants", "image_attribution")
    op.drop_column("restaurants", "image_source")
    op.drop_column("restaurants", "image_url")
    op.drop_column("restaurants", "price_band")
