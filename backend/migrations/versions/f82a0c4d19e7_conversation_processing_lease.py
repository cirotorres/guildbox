"""conversation processing lease and resumable automation

Revision ID: f82a0c4d19e7
Revises: e61c4b7a930d
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f82a0c4d19e7"
down_revision: str | None = "e61c4b7a930d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("ai_processing_message_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "ai_processing_started_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.create_foreign_key(
        "fk_conversations_ai_processing_message",
        "conversations",
        "messages",
        ["ai_processing_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_conversations_ai_processing_message_id",
        "conversations",
        ["ai_processing_message_id"],
    )

    op.add_column(
        "messages",
        sa.Column("in_reply_to_message_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "messages", sa.Column("automation_action", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "messages",
        sa.Column("automation_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_messages_in_reply_to_message",
        "messages",
        "messages",
        ["in_reply_to_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_messages_in_reply_to_message_id",
        "messages",
        ["in_reply_to_message_id"],
    )
    op.create_index(
        "uq_messages_automated_reply",
        "messages",
        ["in_reply_to_message_id"],
        unique=True,
        postgresql_where=sa.text("in_reply_to_message_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_messages_automated_reply", table_name="messages")
    op.drop_index("ix_messages_in_reply_to_message_id", table_name="messages")
    op.drop_constraint(
        "fk_messages_in_reply_to_message", "messages", type_="foreignkey"
    )
    op.drop_column("messages", "automation_completed_at")
    op.drop_column("messages", "automation_action")
    op.drop_column("messages", "in_reply_to_message_id")
    op.drop_index(
        "ix_conversations_ai_processing_message_id", table_name="conversations"
    )
    op.drop_constraint(
        "fk_conversations_ai_processing_message",
        "conversations",
        type_="foreignkey",
    )
    op.drop_column("conversations", "ai_processing_started_at")
    op.drop_column("conversations", "ai_processing_message_id")
