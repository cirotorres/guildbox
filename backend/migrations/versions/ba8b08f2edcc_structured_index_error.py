"""structured index error and queue timestamps

Spec 0007: erro da última reindexação e marcas de tempo da fila
(`requested_at` ao entrar em `queued`, `started_at` ao entrar em `indexing`),
usadas pela recuperação de reindexação órfã (emenda E4). Os novos valores de
`structured_index_status` (`queued`, `indexing`) são strings, sem constraint.

Revision ID: ba8b08f2edcc
Revises: 298487d00b28
Create Date: 2026-10-27 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ba8b08f2edcc"
down_revision: str | None = "298487d00b28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("knowledge_bases", sa.Column("structured_index_error", sa.Text(), nullable=True))
    op.add_column(
        "knowledge_bases",
        sa.Column("structured_index_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column("structured_index_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    # O schema anterior só conhece pending/ready/failed.
    op.execute(
        "UPDATE knowledge_bases SET structured_index_status = 'pending' "
        "WHERE structured_index_status IN ('queued', 'indexing')"
    )
    op.drop_column("knowledge_bases", "structured_index_started_at")
    op.drop_column("knowledge_bases", "structured_index_requested_at")
    op.drop_column("knowledge_bases", "structured_index_error")
