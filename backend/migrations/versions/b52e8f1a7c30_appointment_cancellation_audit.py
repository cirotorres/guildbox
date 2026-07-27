"""appointment cancellation audit

Revision ID: b52e8f1a7c30
Revises: a47d9c2e6b10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b52e8f1a7c30"
down_revision: str | None = "a47d9c2e6b10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "appointments",
        sa.Column("cancelled_by_user_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "appointments",
        sa.Column("cancellation_reason", sa.String(length=1000), nullable=True),
    )
    op.create_foreign_key(
        "fk_appointments_cancelled_by_user",
        "appointments",
        "users",
        ["cancelled_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_appointments_cancelled_by_user",
        "appointments",
        type_="foreignkey",
    )
    op.drop_column("appointments", "cancellation_reason")
    op.drop_column("appointments", "cancelled_by_user_id")
