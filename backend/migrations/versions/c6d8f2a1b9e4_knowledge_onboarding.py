"""knowledge onboarding

Revision ID: c6d8f2a1b9e4
Revises: a8d2f4b9c701
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c6d8f2a1b9e4"
down_revision: str | None = "a8d2f4b9c701"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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

    op.create_table(
        "knowledge_onboarding_runs",
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=True),
        sa.Column("template_code", sa.String(length=100), nullable=False),
        sa.Column("template_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column(
            "answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "generated_preview",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("completion_score", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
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
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["template_id"], ["knowledge_onboarding_templates.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_knowledge_onboarding_runs_company_id",
        "knowledge_onboarding_runs",
        ["company_id"],
    )
    op.create_index(
        "ix_knowledge_onboarding_runs_knowledge_base_id",
        "knowledge_onboarding_runs",
        ["knowledge_base_id"],
    )
    op.create_index(
        "ix_knowledge_onboarding_runs_company_base_status",
        "knowledge_onboarding_runs",
        ["company_id", "knowledge_base_id", "status"],
    )
    op.create_index(
        "ix_knowledge_onboarding_runs_template",
        "knowledge_onboarding_runs",
        ["template_code", "template_version"],
    )

    op.create_table(
        "knowledge_onboarding_publications",
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("source_code", sa.String(length=160), nullable=False),
        sa.Column("target_kind", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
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
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["run_id"], ["knowledge_onboarding_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["knowledge.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_knowledge_onboarding_publications_company_id",
        "knowledge_onboarding_publications",
        ["company_id"],
    )
    op.create_index(
        "ix_knowledge_onboarding_publications_knowledge_base_id",
        "knowledge_onboarding_publications",
        ["knowledge_base_id"],
    )
    op.create_index(
        "ix_knowledge_onboarding_publications_run",
        "knowledge_onboarding_publications",
        ["company_id", "run_id"],
    )
    op.create_index(
        "ix_knowledge_onboarding_publications_source",
        "knowledge_onboarding_publications",
        ["company_id", "knowledge_base_id", "source_code", "target_kind"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_knowledge_onboarding_publications_source",
        table_name="knowledge_onboarding_publications",
    )
    op.drop_index(
        "ix_knowledge_onboarding_publications_run",
        table_name="knowledge_onboarding_publications",
    )
    op.drop_index(
        "ix_knowledge_onboarding_publications_knowledge_base_id",
        table_name="knowledge_onboarding_publications",
    )
    op.drop_index(
        "ix_knowledge_onboarding_publications_company_id",
        table_name="knowledge_onboarding_publications",
    )
    op.drop_table("knowledge_onboarding_publications")
    op.drop_index(
        "ix_knowledge_onboarding_runs_template",
        table_name="knowledge_onboarding_runs",
    )
    op.drop_index(
        "ix_knowledge_onboarding_runs_company_base_status",
        table_name="knowledge_onboarding_runs",
    )
    op.drop_index(
        "ix_knowledge_onboarding_runs_knowledge_base_id",
        table_name="knowledge_onboarding_runs",
    )
    op.drop_index(
        "ix_knowledge_onboarding_runs_company_id",
        table_name="knowledge_onboarding_runs",
    )
    op.drop_table("knowledge_onboarding_runs")
    op.drop_index(
        "uq_knowledge_onboarding_templates_code_version",
        table_name="knowledge_onboarding_templates",
    )
    op.drop_table("knowledge_onboarding_templates")
