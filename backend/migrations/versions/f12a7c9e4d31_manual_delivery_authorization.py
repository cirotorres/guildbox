"""manual authorization for outbound delivery

Revision ID: f12a7c9e4d31
Revises: e58c9a3d7b40
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f12a7c9e4d31"
down_revision: str | None = "e58c9a3d7b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation_jobs",
        sa.Column("delivery_authorized_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversation_jobs",
        sa.Column("delivery_authorized_by_user_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_conversation_jobs_delivery_authorized_by",
        "conversation_jobs",
        "users",
        ["delivery_authorized_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_conversation_jobs_delivery_authorized_by",
        "conversation_jobs",
        type_="foreignkey",
    )
    op.drop_column("conversation_jobs", "delivery_authorized_by_user_id")
    op.drop_column("conversation_jobs", "delivery_authorized_at")
