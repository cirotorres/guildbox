"""company profile, policies and agent behavior (schema)

Spec 0003, migration A: somente schema compatível com o código anterior.
Cria `company_profiles`, `customer_policies`, as colunas de comportamento e
refinamento do Agent e `knowledge_bases.is_primary`; em
`structured_knowledge_embeddings` adiciona `id` próprio como PK e torna
`knowledge_id` nullable (o Perfil não é linha de `knowledge`). Nenhuma tabela,
coluna ou dado é removido aqui: a conversão de dados e o `DROP` de
`company_rules` ficam na migration B (`68a3dc740060`).

Revision ID: b141b129d766
Revises: b6a4f8d2c913
Create Date: 2026-10-27 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b141b129d766"
down_revision: str | None = "b6a4f8d2c913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EMPTY_LIST = sa.text("'[]'::jsonb")


def _json_list(name: str) -> sa.Column:
    return sa.Column(
        name, postgresql.JSONB(astext_type=sa.Text()), server_default=_EMPTY_LIST, nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "company_profiles",
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("public_name", sa.String(length=120), nullable=True),
        sa.Column("segment", sa.String(length=120), nullable=True),
        sa.Column("short_description", sa.Text(), nullable=True),
        _json_list("main_offers"),
        _json_list("differentiators"),
        _json_list("not_served"),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("reference_point", sa.String(length=200), nullable=True),
        sa.Column("service_hours", sa.Text(), nullable=True),
        sa.Column("holidays", sa.Text(), nullable=True),
        _json_list("payment_methods"),
        sa.Column("parking_or_access", sa.Text(), nullable=True),
        _json_list("official_contacts"),
        sa.Column("content_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
        sa.PrimaryKeyConstraint("company_id"),
    )

    op.create_table(
        "customer_policies",
        sa.Column("knowledge_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_id"], ["knowledge.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("knowledge_id"),
    )

    op.add_column(
        "agents",
        sa.Column(
            "emoji_usage", sa.String(length=20), server_default=sa.text("'few'"), nullable=False
        ),
    )
    op.add_column("agents", sa.Column("disclosure", sa.Text(), nullable=True))
    op.add_column("agents", _json_list("handoff_rules"))
    op.add_column("agents", _json_list("forbidden_topics"))
    op.add_column("agents", _json_list("never_promise"))
    op.add_column("agents", sa.Column("profile_extra_context", sa.Text(), nullable=True))
    op.add_column("agents", _json_list("profile_excluded_fields"))

    op.add_column(
        "knowledge_bases",
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "uq_knowledge_bases_primary_per_company",
        "knowledge_bases",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )

    op.add_column(
        "structured_knowledge_embeddings",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
    )
    op.drop_constraint(
        "structured_knowledge_embeddings_pkey",
        "structured_knowledge_embeddings",
        type_="primary",
    )
    op.create_primary_key(
        "structured_knowledge_embeddings_pkey", "structured_knowledge_embeddings", ["id"]
    )
    op.alter_column(
        "structured_knowledge_embeddings", "knowledge_id", existing_type=sa.UUID(), nullable=True
    )
    op.create_index(
        "ix_structured_knowledge_embeddings_knowledge_id",
        "structured_knowledge_embeddings",
        ["knowledge_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_structured_knowledge_embeddings_knowledge_id",
        table_name="structured_knowledge_embeddings",
    )
    # Fontes sem `knowledge_id` (Perfil) não cabem no schema anterior; o índice
    # é derivado e pode ser reconstruído.
    op.execute("DELETE FROM structured_knowledge_embeddings WHERE knowledge_id IS NULL")
    op.alter_column(
        "structured_knowledge_embeddings", "knowledge_id", existing_type=sa.UUID(), nullable=False
    )
    op.drop_constraint(
        "structured_knowledge_embeddings_pkey",
        "structured_knowledge_embeddings",
        type_="primary",
    )
    op.create_primary_key(
        "structured_knowledge_embeddings_pkey",
        "structured_knowledge_embeddings",
        ["knowledge_id"],
    )
    op.drop_column("structured_knowledge_embeddings", "id")

    op.drop_index("uq_knowledge_bases_primary_per_company", table_name="knowledge_bases")
    op.drop_column("knowledge_bases", "is_primary")

    for column in (
        "profile_excluded_fields",
        "profile_extra_context",
        "never_promise",
        "forbidden_topics",
        "handoff_rules",
        "disclosure",
        "emoji_usage",
    ):
        op.drop_column("agents", column)

    op.drop_table("customer_policies")
    op.drop_table("company_profiles")
