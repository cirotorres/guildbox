"""knowledge bases and agent associations

Revision ID: d91b4a2e6c30
Revises: c7a5f10d92e4
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d91b4a2e6c30"
down_revision: str | None = "c7a5f10d92e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "knowledge_bases",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_knowledge_bases_company_id"),
        "knowledge_bases",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "uq_knowledge_bases_company_name_ci",
        "knowledge_bases",
        ["company_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_table(
        "agent_knowledge_bases",
        sa.Column("agent_id", sa.UUID(), nullable=False),
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("agent_id", "knowledge_base_id"),
    )
    op.create_index(
        op.f("ix_agent_knowledge_bases_company_id"),
        "agent_knowledge_bases",
        ["company_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_agent_knowledge_bases_company_id"),
        table_name="agent_knowledge_bases",
    )
    op.drop_table("agent_knowledge_bases")
    op.drop_index(
        "uq_knowledge_bases_company_name_ci", table_name="knowledge_bases"
    )
    op.drop_index(
        op.f("ix_knowledge_bases_company_id"), table_name="knowledge_bases"
    )
    op.drop_table("knowledge_bases")
