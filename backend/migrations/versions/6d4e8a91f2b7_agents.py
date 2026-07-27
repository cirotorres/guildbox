"""agents

Revision ID: 6d4e8a91f2b7
Revises: 834da0591610
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6d4e8a91f2b7"
down_revision: str | None = "834da0591610"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("channel_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("personality", sa.Text(), nullable=False),
        sa.Column("communication_tone", sa.String(length=255), nullable=False),
        sa.Column("behavior_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "weekly_schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("outside_hours_behavior", sa.String(length=32), nullable=False),
        sa.Column("outside_hours_message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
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
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_agents_channel_id"), "agents", ["channel_id"], unique=False)
    op.create_index(op.f("ix_agents_company_id"), "agents", ["company_id"], unique=False)
    op.create_index(
        "uq_one_active_agent_per_channel",
        "agents",
        ["channel_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_one_active_agent_per_channel",
        table_name="agents",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_index(op.f("ix_agents_company_id"), table_name="agents")
    op.drop_index(op.f("ix_agents_channel_id"), table_name="agents")
    op.drop_table("agents")
