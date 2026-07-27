"""durable conversation worker outbox

Revision ID: b73e1a9c4f20
Revises: a19c7e4b2d60
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b73e1a9c4f20"
down_revision: str | None = "a19c7e4b2d60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversation_jobs",
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("inbound_message_id", sa.UUID(), nullable=True),
        sa.Column("outbound_message_id", sa.UUID(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("leased_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=50), nullable=True),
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
            ["company_id"], ["companies.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["inbound_message_id"], ["messages.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["outbound_message_id"], ["messages.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_conversation_jobs_company_id", "conversation_jobs", ["company_id"]
    )
    op.create_index(
        "ix_conversation_jobs_due",
        "conversation_jobs",
        ["status", "available_at"],
    )
    op.create_index(
        "ix_conversation_jobs_company_created",
        "conversation_jobs",
        ["company_id", "created_at"],
    )
    op.create_index(
        "uq_conversation_jobs_inbound",
        "conversation_jobs",
        ["job_type", "inbound_message_id"],
        unique=True,
        postgresql_where=sa.text("inbound_message_id IS NOT NULL"),
    )
    op.create_index(
        "uq_conversation_jobs_outbound",
        "conversation_jobs",
        ["job_type", "outbound_message_id"],
        unique=True,
        postgresql_where=sa.text("outbound_message_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("conversation_jobs")
