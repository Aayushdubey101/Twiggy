"""Add pg_trgm extension and fast search indexes for restaurants and dishes.

Revision ID: 003_fast_search_trgm_indexes
Revises: 002_catalog_enrichment
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "003_fast_search_trgm_indexes"
down_revision: str | None = "002_catalog_enrichment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_restaurants_city_lower "
        "ON restaurants (lower(city))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_restaurants_name_trgm "
        "ON restaurants USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_restaurants_area_trgm "
        "ON restaurants USING gin (area gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_menu_items_name_trgm "
        "ON menu_items USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_menu_items_category_trgm "
        "ON menu_items USING gin (category gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_menu_items_category_trgm")
    op.execute("DROP INDEX IF EXISTS ix_menu_items_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_restaurants_area_trgm")
    op.execute("DROP INDEX IF EXISTS ix_restaurants_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_restaurants_city_lower")
