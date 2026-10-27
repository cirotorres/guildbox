"""structured knowledge embeddings

Revision ID: f9b1c3d4e5a6
Revises: c6d8f2a1b9e4
Create Date: 2026-08-04 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector


revision: str = "f9b1c3d4e5a6"
down_revision: str | None = "c6d8f2a1b9e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "structured_knowledge_embeddings",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", Vector(dim=768), nullable=False),
        sa.Column("embedding_model", sa.String(length=255), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.ForeignKeyConstraint(["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_company_id",
        "structured_knowledge_embeddings",
        ["company_id"],
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_knowledge_base_id",
        "structured_knowledge_embeddings",
        ["knowledge_base_id"],
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_content_hash",
        "structured_knowledge_embeddings",
        ["content_hash"],
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_company_base",
        "structured_knowledge_embeddings",
        ["company_id", "knowledge_base_id"],
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_embedding_hnsw",
        "structured_knowledge_embeddings",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index(
        "ix_structured_knowledge_embeddings_embedding_hnsw",
        table_name="structured_knowledge_embeddings",
    )
    op.drop_index(
        "ix_structured_knowledge_embeddings_company_base",
        table_name="structured_knowledge_embeddings",
    )
    op.drop_index(
        "ix_structured_knowledge_embeddings_content_hash",
        table_name="structured_knowledge_embeddings",
    )
    op.drop_index(
        "ix_structured_knowledge_embeddings_knowledge_base_id",
        table_name="structured_knowledge_embeddings",
    )
    op.drop_index(
        "ix_structured_knowledge_embeddings_company_id",
        table_name="structured_knowledge_embeddings",
    )
    op.drop_table("structured_knowledge_embeddings")
