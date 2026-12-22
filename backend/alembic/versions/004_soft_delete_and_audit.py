"""Additive soft-delete status, catalog_version, and tool_call_audit_logs table.

Revision ID: 004_soft_delete_and_audit
Revises: 003_fast_search_trgm_indexes
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "004_soft_delete_and_audit"
down_revision: str | None = "003_fast_search_trgm_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "restaurants",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
    )
    op.add_column(
        "restaurants",
        sa.Column("catalog_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_check_constraint(
        op.f("ck_restaurants_valid_status"),
        "restaurants",
        "status IN ('active', 'inactive', 'closed', 'deleted')",
    )
    op.create_index("ix_restaurants_status", "restaurants", ["status"], unique=False)

    op.create_table(
        "tool_call_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_id", sa.String(length=100), nullable=True),
        sa.Column("channel", sa.String(length=30), nullable=False, server_default="mcp"),
        sa.Column("tool_name", sa.String(length=80), nullable=False),
        sa.Column("sanitized_args", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ok"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tool_call_audit_logs")),
    )
    op.create_index(
        "ix_tool_call_audit_logs_user_created",
        "tool_call_audit_logs",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_tool_call_audit_logs_tool_name",
        "tool_call_audit_logs",
        ["tool_name"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_tool_call_audit_logs_tool_name", table_name="tool_call_audit_logs")
    op.drop_index("ix_tool_call_audit_logs_user_created", table_name="tool_call_audit_logs")
    op.drop_table("tool_call_audit_logs")
    op.drop_index("ix_restaurants_status", table_name="restaurants")
    op.drop_constraint(op.f("ck_restaurants_valid_status"), "restaurants", type_="check")
    op.drop_column("restaurants", "catalog_version")
    op.drop_column("restaurants", "status")
