"""customer conversation message history

Revision ID: e61c4b7a930d
Revises: d15f8a63bc42
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e61c4b7a930d"
down_revision: str | None = "d15f8a63bc42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("external_provider", sa.String(length=50), nullable=True),
        sa.Column("external_customer_id", sa.String(length=255), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customers_company_id", "customers", ["company_id"])
    op.create_index(
        "ix_customers_company_updated", "customers", ["company_id", "updated_at"]
    )
    op.create_index(
        "uq_customers_external_identity",
        "customers",
        ["company_id", "external_provider", "external_customer_id"],
        unique=True,
        postgresql_where=sa.text("external_customer_id IS NOT NULL"),
    )

    op.create_table(
        "conversations",
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("channel_id", sa.UUID(), nullable=True),
        sa.Column("agent_id", sa.UUID(), nullable=True),
        sa.Column("assigned_user_id", sa.UUID(), nullable=True),
        sa.Column("channel_type_snapshot", sa.String(length=20), nullable=False),
        sa.Column("channel_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("agent_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("assigned_user_name_snapshot", sa.String(length=255), nullable=True),
        sa.Column("external_provider", sa.String(length=50), nullable=True),
        sa.Column("external_conversation_id", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("handoff_reason", sa.Text(), nullable=True),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_message_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("memory_reset_at", sa.DateTime(timezone=True), nullable=True),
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
            ["assigned_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["channel_id"], ["channels.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_agent_id", "conversations", ["agent_id"])
    op.create_index("ix_conversations_channel_id", "conversations", ["channel_id"])
    op.create_index("ix_conversations_company_id", "conversations", ["company_id"])
    op.create_index("ix_conversations_customer_id", "conversations", ["customer_id"])
    op.create_index(
        "ix_conversations_company_status", "conversations", ["company_id", "status"]
    )
    op.create_index(
        "ix_conversations_company_last_message",
        "conversations",
        ["company_id", "last_message_at"],
    )
    op.create_index(
        "ix_conversations_customer", "conversations", ["customer_id", "last_message_at"]
    )
    op.create_index(
        "ix_conversations_assigned_user",
        "conversations",
        ["assigned_user_id", "status"],
    )
    op.create_index(
        "uq_conversations_external_identity",
        "conversations",
        [
            "company_id",
            "channel_id",
            "external_provider",
            "external_conversation_id",
        ],
        unique=True,
        postgresql_where=sa.text("external_conversation_id IS NOT NULL"),
    )

    op.create_table(
        "messages",
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("author_user_id", sa.UUID(), nullable=True),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("sender_type", sa.String(length=16), nullable=False),
        sa.Column("author_name_snapshot", sa.String(length=255), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "content_type",
            sa.String(length=50),
            server_default=sa.text("'text'"),
            nullable=False,
        ),
        sa.Column("external_provider", sa.String(length=50), nullable=True),
        sa.Column("external_message_id", sa.String(length=255), nullable=True),
        sa.Column("delivery_status", sa.String(length=24), nullable=False),
        sa.Column(
            "needs_human", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "warning_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "ai_sources", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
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
            ["author_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_messages_author_user_id", "messages", ["author_user_id"])
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_index(
        "ix_messages_conversation_occurred",
        "messages",
        ["conversation_id", "occurred_at"],
    )
    op.create_index(
        "uq_messages_external_identity",
        "messages",
        ["conversation_id", "external_provider", "external_message_id"],
        unique=True,
        postgresql_where=sa.text("external_message_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_messages_external_identity", table_name="messages")
    op.drop_index("ix_messages_conversation_occurred", table_name="messages")
    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_index("ix_messages_author_user_id", table_name="messages")
    op.drop_table("messages")
    op.drop_index("uq_conversations_external_identity", table_name="conversations")
    op.drop_index("ix_conversations_assigned_user", table_name="conversations")
    op.drop_index("ix_conversations_customer", table_name="conversations")
    op.drop_index("ix_conversations_company_last_message", table_name="conversations")
    op.drop_index("ix_conversations_company_status", table_name="conversations")
    op.drop_index("ix_conversations_customer_id", table_name="conversations")
    op.drop_index("ix_conversations_company_id", table_name="conversations")
    op.drop_index("ix_conversations_channel_id", table_name="conversations")
    op.drop_index("ix_conversations_agent_id", table_name="conversations")
    op.drop_table("conversations")
    op.drop_index("uq_customers_external_identity", table_name="customers")
    op.drop_index("ix_customers_company_updated", table_name="customers")
    op.drop_index("ix_customers_company_id", table_name="customers")
    op.drop_table("customers")
