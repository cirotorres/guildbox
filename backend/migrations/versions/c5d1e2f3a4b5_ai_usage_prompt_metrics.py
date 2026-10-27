"""ai usage prompt metrics

Spec 0005: tamanho do prompt enviado e quantidade de fontes do turno, para
acompanhar o efeito dos orçamentos por bloco. Nulos nos registros antigos.

Revision ID: c5d1e2f3a4b5
Revises: ba8b08f2edcc
Create Date: 2026-10-27 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5d1e2f3a4b5"
down_revision: str | None = "ba8b08f2edcc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ai_usage_records", sa.Column("prompt_characters", sa.Integer(), nullable=True))
    op.add_column("ai_usage_records", sa.Column("evidence_count", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("ai_usage_records", "evidence_count")
    op.drop_column("ai_usage_records", "prompt_characters")
