"""company scoped onboarding runs

Spec 0004: runs de onboarding passam a pertencer à Company. Torna
`knowledge_base_id` opcional, adiciona `published_base_id` e
`agent_behavior_applied_at` e garante um rascunho por Company. Antes do índice
único, arquiva os rascunhos legados excedentes, mantendo o mais recente por
`updated_at` de cada Company.

`downgrade()` devolve uma Base a runs sem Base (a de publicação ou a principal)
e apaga os que não têm nenhuma; o arquivamento de rascunhos não é desfeito.

Revision ID: 298487d00b28
Revises: 68a3dc740060
Create Date: 2026-10-27 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "298487d00b28"
down_revision: str | None = "68a3dc740060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DRAFT_STATUSES = "status IN ('draft', 'ready_to_publish')"


def upgrade() -> None:
    op.alter_column(
        "knowledge_onboarding_runs", "knowledge_base_id", existing_type=sa.UUID(), nullable=True
    )
    op.add_column(
        "knowledge_onboarding_runs", sa.Column("published_base_id", sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        "knowledge_onboarding_runs_published_base_id_fkey",
        "knowledge_onboarding_runs",
        "knowledge_bases",
        ["published_base_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "knowledge_onboarding_runs",
        sa.Column("agent_behavior_applied_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Runs já publicados ganham a Base onde foram publicados.
    op.execute(
        "UPDATE knowledge_onboarding_runs SET published_base_id = knowledge_base_id "
        "WHERE status = 'published' AND published_base_id IS NULL"
    )
    op.execute(
        f"""
        UPDATE knowledge_onboarding_runs AS r SET status = 'archived', updated_at = now()
        FROM (
            SELECT id, row_number() OVER (
                PARTITION BY company_id ORDER BY updated_at DESC, created_at DESC, id
            ) AS position
            FROM knowledge_onboarding_runs
            WHERE {_DRAFT_STATUSES}
        ) AS ranked
        WHERE r.id = ranked.id AND ranked.position > 1
        """
    )
    op.create_index(
        "uq_onboarding_runs_one_draft_per_company",
        "knowledge_onboarding_runs",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text(_DRAFT_STATUSES),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_onboarding_runs_one_draft_per_company", table_name="knowledge_onboarding_runs"
    )
    op.execute(
        """
        UPDATE knowledge_onboarding_runs AS r
        SET knowledge_base_id = COALESCE(
            r.published_base_id,
            (SELECT kb.id FROM knowledge_bases AS kb
             WHERE kb.company_id = r.company_id AND kb.is_primary LIMIT 1)
        )
        WHERE r.knowledge_base_id IS NULL
        """
    )
    op.execute("DELETE FROM knowledge_onboarding_runs WHERE knowledge_base_id IS NULL")
    op.drop_column("knowledge_onboarding_runs", "agent_behavior_applied_at")
    op.drop_constraint(
        "knowledge_onboarding_runs_published_base_id_fkey",
        "knowledge_onboarding_runs",
        type_="foreignkey",
    )
    op.drop_column("knowledge_onboarding_runs", "published_base_id")
    op.alter_column(
        "knowledge_onboarding_runs", "knowledge_base_id", existing_type=sa.UUID(), nullable=False
    )
