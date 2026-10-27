"""catalog trigram

Spec 0006: `pg_trgm` e índices GIN para a consulta estruturada do catálogo
(`knowledge.name` e `catalog_items.category`). O downgrade remove só os
índices: a extensão pode ser usada por outros objetos e não guarda dados.

Revision ID: d7e8f9a0b1c2
Revises: c5d1e2f3a4b5
Create Date: 2026-10-27 19:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d7e8f9a0b1c2"
down_revision: str | None = "c5d1e2f3a4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_knowledge_name_trgm",
        "knowledge",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_catalog_items_category_trgm",
        "catalog_items",
        ["category"],
        postgresql_using="gin",
        postgresql_ops={"category": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_catalog_items_category_trgm", table_name="catalog_items")
    op.drop_index("ix_knowledge_name_trgm", table_name="knowledge")
