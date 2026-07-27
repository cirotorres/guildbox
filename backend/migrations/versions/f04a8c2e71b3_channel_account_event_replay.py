"""channel account event replay

Revision ID: f04a8c2e71b3
Revises: eb4c2d7f91a0
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f04a8c2e71b3"
down_revision: str | None = "eb4c2d7f91a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "channel_account_events",
        sa.Column("channel_id", sa.UUID(), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("external_event_id", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("outcome", sa.String(length=40), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["channel_id"], ["channels.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_channel_account_events_company_id",
        "channel_account_events",
        ["company_id"],
    )
    op.create_index(
        "uq_channel_account_events_provider_event",
        "channel_account_events",
        ["provider", "external_event_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_channel_account_events_provider_event",
        table_name="channel_account_events",
    )
    op.drop_index(
        "ix_channel_account_events_company_id",
        table_name="channel_account_events",
    )
    op.drop_table("channel_account_events")
