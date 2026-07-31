"""agent avatar id

Revision ID: d7a4e2c9f180
Revises: f3a9b8c7d6e5
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7a4e2c9f180"
down_revision: str | None = "f3a9b8c7d6e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column(
            "avatar_id",
            sa.String(length=64),
            server_default="icon-f-1",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("agents", "avatar_id")
