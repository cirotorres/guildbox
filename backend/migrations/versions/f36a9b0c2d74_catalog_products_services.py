"""structured products and services catalog

Revision ID: f36a9b0c2d74
Revises: e42c7d8f1a65
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f36a9b0c2d74"
down_revision: str | None = "e42c7d8f1a65"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("knowledge", sa.Column("name", sa.String(length=255), nullable=True))
    op.create_index(
        "uq_catalog_item_name_per_base_kind_ci",
        "knowledge",
        ["company_id", "knowledge_base_id", "kind", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text(
            "kind IN ('product', 'service') AND name IS NOT NULL"
        ),
    )
    op.create_table(
        "catalog_items",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("price_mode", sa.String(length=20), nullable=False),
        sa.Column("price_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("availability", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "char_length(currency) = 3", name="ck_catalog_currency_length"
        ),
        sa.CheckConstraint(
            "(price_mode = 'on_request' AND price_amount IS NULL) OR "
            "(price_mode IN ('fixed', 'starting_at') AND price_amount IS NOT NULL "
            "AND price_amount >= 0)",
            name="ck_catalog_price_mode_amount",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )
    op.create_table(
        "product_details",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("sku", sa.String(length=100), nullable=True),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(
            ["knowledge_id"], ["catalog_items.knowledge_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )
    op.create_table(
        "service_details",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column("requires_scheduling", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes > 0",
            name="ck_service_positive_duration",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_id"], ["catalog_items.knowledge_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )


def downgrade() -> None:
    op.drop_table("service_details")
    op.drop_table("product_details")
    op.drop_table("catalog_items")
    op.drop_index(
        "uq_catalog_item_name_per_base_kind_ci",
        table_name="knowledge",
        postgresql_where=sa.text(
            "kind IN ('product', 'service') AND name IS NOT NULL"
        ),
    )
    op.drop_column("knowledge", "name")
