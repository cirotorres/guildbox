"""Schema da spec 0006: trigram para a consulta estruturada do catálogo."""

import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.no_db
def test_pg_trgm_and_indexes_exist() -> None:
    with engine.connect() as connection:
        extension = connection.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'pg_trgm'")
        ).scalar()
        indexes = {
            row["indexname"]: row["indexdef"]
            for row in connection.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE indexname IN "
                    "('ix_knowledge_name_trgm', 'ix_catalog_items_category_trgm')"
                )
            ).mappings()
        }
        similarity = connection.execute(text("SELECT similarity('barba', 'brba')")).scalar()

    assert extension == "pg_trgm"
    assert "USING gin (name gin_trgm_ops)" in indexes["ix_knowledge_name_trgm"]
    assert "USING gin (category gin_trgm_ops)" in indexes["ix_catalog_items_category_trgm"]
    assert 0 < similarity < 1
