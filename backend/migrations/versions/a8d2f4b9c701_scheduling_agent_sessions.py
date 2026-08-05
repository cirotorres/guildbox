"""scheduling agent v2 sessions

Revision ID: a8d2f4b9c701
Revises: d7a4e2c9f180
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a8d2f4b9c701"
down_revision: str | None = "d7a4e2c9f180"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduling_agent_sessions",
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("owner_agent_id", sa.UUID(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="collecting",
            nullable=False,
        ),
        sa.Column(
            "memory",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("last_message_id", sa.UUID(), nullable=True),
        sa.Column("turn_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_appointment_id", sa.UUID(), nullable=True),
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
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_agent_id"], ["agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["completed_appointment_id"], ["appointments.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_scheduling_agent_sessions_company_id",
        "scheduling_agent_sessions",
        ["company_id"],
    )
    op.create_index(
        "ix_scheduling_agent_sessions_conversation_id",
        "scheduling_agent_sessions",
        ["conversation_id"],
    )
    op.create_index(
        "ix_scheduling_agent_sessions_company_status",
        "scheduling_agent_sessions",
        ["company_id", "status"],
    )
    op.create_index(
        "ix_scheduling_agent_sessions_owner_agent",
        "scheduling_agent_sessions",
        ["owner_agent_id"],
    )
    op.create_index(
        "uq_scheduling_agent_sessions_active_conversation",
        "scheduling_agent_sessions",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('collecting', 'offering_slots', 'awaiting_confirmation')"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_scheduling_agent_sessions_active_conversation",
        table_name="scheduling_agent_sessions",
    )
    op.drop_index(
        "ix_scheduling_agent_sessions_owner_agent",
        table_name="scheduling_agent_sessions",
    )
    op.drop_index(
        "ix_scheduling_agent_sessions_company_status",
        table_name="scheduling_agent_sessions",
    )
    op.drop_index(
        "ix_scheduling_agent_sessions_conversation_id",
        table_name="scheduling_agent_sessions",
    )
    op.drop_index(
        "ix_scheduling_agent_sessions_company_id",
        table_name="scheduling_agent_sessions",
    )
    op.drop_table("scheduling_agent_sessions")
