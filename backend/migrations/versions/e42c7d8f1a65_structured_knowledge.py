"""structured company rules and faqs

Revision ID: e42c7d8f1a65
Revises: d91b4a2e6c30
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e42c7d8f1a65"
down_revision: str | None = "d91b4a2e6c30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "content_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.create_table(
        "knowledge",
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_knowledge_company_id"),
        "knowledge",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_knowledge_base_id"),
        "knowledge",
        ["knowledge_base_id"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_company_base_kind_status",
        "knowledge",
        ["company_id", "knowledge_base_id", "kind", "status"],
        unique=False,
    )
    op.create_table(
        "company_rules",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )
    op.create_table(
        "frequently_asked_questions",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )


def downgrade() -> None:
    op.drop_table("frequently_asked_questions")
    op.drop_table("company_rules")
    op.drop_index(
        "ix_knowledge_company_base_kind_status", table_name="knowledge"
    )
    op.drop_index(
        op.f("ix_knowledge_knowledge_base_id"), table_name="knowledge"
    )
    op.drop_index(op.f("ix_knowledge_company_id"), table_name="knowledge")
    op.drop_table("knowledge")
    op.drop_column("knowledge_bases", "content_version")
