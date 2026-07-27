"""agent change requests

Revision ID: b3197f4ac825
Revises: 6d4e8a91f2b7
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3197f4ac825"
down_revision: str | None = "6d4e8a91f2b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column("config_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_table(
        "agent_change_requests",
        sa.Column("agent_id", sa.UUID(), nullable=False),
        sa.Column("requested_by_user_id", sa.UUID(), nullable=True),
        sa.Column("requested_by_name", sa.String(length=255), nullable=False),
        sa.Column("proposed_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("base_config_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by_user_id", sa.UUID(), nullable=True),
        sa.Column("reviewed_by_name", sa.String(length=255), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_agent_change_requests_agent_id"),
        "agent_change_requests",
        ["agent_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_change_requests_company_id"),
        "agent_change_requests",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_change_requests_company_status",
        "agent_change_requests",
        ["company_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_change_requests_requested_by_user_id"),
        "agent_change_requests",
        ["requested_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_agent_change_requests_reviewed_by_user_id"),
        "agent_change_requests",
        ["reviewed_by_user_id"],
        unique=False,
    )
    op.create_index(
        "uq_one_pending_change_request_per_agent",
        "agent_change_requests",
        ["agent_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_one_pending_change_request_per_agent",
        table_name="agent_change_requests",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(
        op.f("ix_agent_change_requests_reviewed_by_user_id"),
        table_name="agent_change_requests",
    )
    op.drop_index(
        op.f("ix_agent_change_requests_requested_by_user_id"),
        table_name="agent_change_requests",
    )
    op.drop_index("ix_agent_change_requests_company_status", table_name="agent_change_requests")
    op.drop_index(op.f("ix_agent_change_requests_company_id"), table_name="agent_change_requests")
    op.drop_index(op.f("ix_agent_change_requests_agent_id"), table_name="agent_change_requests")
    op.drop_table("agent_change_requests")
    op.drop_column("agents", "config_version")
