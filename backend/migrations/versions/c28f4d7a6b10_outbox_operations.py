"""outbox operational requeue audit

Revision ID: c28f4d7a6b10
Revises: b73e1a9c4f20
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c28f4d7a6b10"
down_revision: str | None = "b73e1a9c4f20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation_jobs",
        sa.Column("requeue_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "conversation_jobs",
        sa.Column("last_requeued_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversation_jobs",
        sa.Column("last_requeued_by_user_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_conversation_jobs_last_requeued_by_user",
        "conversation_jobs",
        "users",
        ["last_requeued_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_conversation_jobs_last_requeued_by_user",
        "conversation_jobs",
        type_="foreignkey",
    )
    op.drop_column("conversation_jobs", "last_requeued_by_user_id")
    op.drop_column("conversation_jobs", "last_requeued_at")
    op.drop_column("conversation_jobs", "requeue_count")
