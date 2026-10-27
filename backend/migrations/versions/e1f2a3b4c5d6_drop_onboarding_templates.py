"""drop onboarding templates

Spec 0009: `knowledge_onboarding_templates` nunca foi usada (o template vem do
JSON versionado em `app/knowledge/onboarding_templates/`) e
`knowledge_onboarding_runs.template_id` sempre ficou nulo; os runs guardam
`template_code`/`template_version`. `appointment_drafts` permanece.

O downgrade recria a tabela e a coluna vazias (nada a restaurar).

Revision ID: e1f2a3b4c5d6
Revises: d7e8f9a0b1c2
Create Date: 2026-10-27 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e1f2a3b4c5d6"
down_revision: str | None = "d7e8f9a0b1c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "knowledge_onboarding_runs_template_id_fkey",
        "knowledge_onboarding_runs",
        type_="foreignkey",
    )
    op.drop_column("knowledge_onboarding_runs", "template_id")
    op.drop_index(
        "uq_knowledge_onboarding_templates_code_version",
        table_name="knowledge_onboarding_templates",
    )
    op.drop_table("knowledge_onboarding_templates")


def downgrade() -> None:
    op.create_table(
        "knowledge_onboarding_templates",
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "schema",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_knowledge_onboarding_templates_code_version",
        "knowledge_onboarding_templates",
        ["code", "version"],
        unique=True,
    )
    op.add_column(
        "knowledge_onboarding_runs", sa.Column("template_id", sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        "knowledge_onboarding_runs_template_id_fkey",
        "knowledge_onboarding_runs",
        "knowledge_onboarding_templates",
        ["template_id"],
        ["id"],
        ondelete="SET NULL",
    )
