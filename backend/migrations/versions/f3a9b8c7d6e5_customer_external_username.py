"""customer external username

Revision ID: f3a9b8c7d6e5
Revises: c4a9d2f6e8b1
Create Date: 2026-07-28 21:18:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "f3a9b8c7d6e5"
down_revision: str | Sequence[str] | None = "c4a9d2f6e8b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("external_username", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("customers", "external_username")
