"""AI usage observability and future accounting hooks

Revision ID: a19c7e4b2d60
Revises: f82a0c4d19e7
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a19c7e4b2d60"
down_revision: str | None = "f82a0c4d19e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_usage_records",
        sa.Column("agent_id", sa.UUID(), nullable=True),
        sa.Column("conversation_id", sa.UUID(), nullable=True),
        sa.Column("inbound_message_id", sa.UUID(), nullable=True),
        sa.Column("outbound_message_id", sa.UUID(), nullable=True),
        sa.Column("origin", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("measured_duration_ms", sa.BigInteger(), nullable=True),
        sa.Column("input_tokens", sa.BigInteger(), nullable=True),
        sa.Column("output_tokens", sa.BigInteger(), nullable=True),
        sa.Column("total_tokens", sa.BigInteger(), nullable=True),
        sa.Column("provider_total_duration_ns", sa.BigInteger(), nullable=True),
        sa.Column("provider_load_duration_ns", sa.BigInteger(), nullable=True),
        sa.Column("provider_prompt_duration_ns", sa.BigInteger(), nullable=True),
        sa.Column("provider_generation_duration_ns", sa.BigInteger(), nullable=True),
        sa.Column("failure_code", sa.String(length=50), nullable=True),
        sa.Column("provider_cost_amount", sa.Numeric(18, 8), nullable=True),
        sa.Column("provider_cost_currency", sa.String(length=3), nullable=True),
        sa.Column("credits_charged", sa.Numeric(18, 6), nullable=True),
        sa.Column("pricing_policy_version", sa.String(length=50), nullable=True),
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
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["inbound_message_id"], ["messages.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["outbound_message_id"], ["messages.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_usage_records_agent_id", "ai_usage_records", ["agent_id"])
    op.create_index(
        "ix_ai_usage_records_company_id", "ai_usage_records", ["company_id"]
    )
    op.create_index(
        "ix_ai_usage_records_inbound_message_id",
        "ai_usage_records",
        ["inbound_message_id"],
    )
    op.create_index(
        "ix_ai_usage_records_outbound_message_id",
        "ai_usage_records",
        ["outbound_message_id"],
    )
    op.create_index(
        "ix_ai_usage_company_created",
        "ai_usage_records",
        ["company_id", "created_at"],
    )
    op.create_index(
        "ix_ai_usage_company_status",
        "ai_usage_records",
        ["company_id", "status"],
    )
    op.create_index(
        "ix_ai_usage_conversation",
        "ai_usage_records",
        ["conversation_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("ai_usage_records")
