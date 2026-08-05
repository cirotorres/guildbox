"""structured index status

Revision ID: b6a4f8d2c913
Revises: f9b1c3d4e5a6
Create Date: 2026-08-04 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "b6a4f8d2c913"
down_revision: str | None = "f9b1c3d4e5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "structured_index_status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column("structured_index_version", sa.Integer(), nullable=True),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column("structured_indexed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("knowledge_bases", "structured_indexed_at")
    op.drop_column("knowledge_bases", "structured_index_version")
    op.drop_column("knowledge_bases", "structured_index_status")
