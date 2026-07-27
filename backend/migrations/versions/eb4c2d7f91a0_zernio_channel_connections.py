"""zernio channel connections

Revision ID: eb4c2d7f91a0
Revises: c31d8e7a4f20
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "eb4c2d7f91a0"
down_revision: str | None = "c31d8e7a4f20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("zernio_profile_id", sa.String(length=255), nullable=True),
    )
    op.create_unique_constraint(
        "uq_companies_zernio_profile_id", "companies", ["zernio_profile_id"]
    )
    op.add_column(
        "channels",
        sa.Column("external_username", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "channels",
        sa.Column(
            "connection_status",
            sa.String(length=24),
            nullable=False,
            server_default="not_connected",
        ),
    )
    op.add_column(
        "channels",
        sa.Column("connection_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "channels",
        sa.Column(
            "health_status",
            sa.String(length=16),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.add_column(
        "channels",
        sa.Column("health_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "channels", sa.Column("can_post", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "channels",
        sa.Column("can_fetch_analytics", sa.Boolean(), nullable=True),
    )
    op.execute(
        """
        UPDATE channels
        SET connection_status = 'connected'
        WHERE external_account_id IS NOT NULL
        """
    )
    op.create_index(
        "uq_channels_zernio_external_account",
        "channels",
        ["external_account_id"],
        unique=True,
        postgresql_where=sa.text("external_account_id IS NOT NULL"),
    )
    op.create_index(
        "uq_channels_pending_connection",
        "channels",
        ["company_id", "type"],
        unique=True,
        postgresql_where=sa.text("connection_status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_channels_pending_connection", table_name="channels")
    op.drop_index("uq_channels_zernio_external_account", table_name="channels")
    op.drop_column("channels", "can_fetch_analytics")
    op.drop_column("channels", "can_post")
    op.drop_column("channels", "health_checked_at")
    op.drop_column("channels", "health_status")
    op.drop_column("channels", "connection_updated_at")
    op.drop_column("channels", "connection_status")
    op.drop_column("channels", "external_username")
    op.drop_constraint(
        "uq_companies_zernio_profile_id", "companies", type_="unique"
    )
    op.drop_column("companies", "zernio_profile_id")
