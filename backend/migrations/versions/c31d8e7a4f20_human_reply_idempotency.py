"""human reply idempotency

Revision ID: c31d8e7a4f20
Revises: f12a7c9e4d31
Create Date: 2026-07-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c31d8e7a4f20"
down_revision: str | None = "f12a7c9e4d31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("client_request_id", sa.UUID(), nullable=True),
    )
    op.create_index(
        "uq_messages_client_request",
        "messages",
        ["conversation_id", "client_request_id"],
        unique=True,
        postgresql_where=sa.text("client_request_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_messages_client_request", table_name="messages")
    op.drop_column("messages", "client_request_id")
