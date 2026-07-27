"""persist normalized delivery target for reconciliation

Revision ID: e58c9a3d7b40
Revises: d47b8e2f5a30
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e58c9a3d7b40"
down_revision: str | None = "d47b8e2f5a30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "channel_events",
        sa.Column("delivery_status", sa.String(length=24), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("channel_events", "delivery_status")
