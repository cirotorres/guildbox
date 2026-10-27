"""Schema da spec 0007: estados de indexação, erro e marcas de tempo (E4)."""

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import engine
from app.knowledge.models import StructuredKnowledgeIndexStatus


@pytest.mark.no_db
def test_index_error_column_exists() -> None:
    with engine.connect() as connection:
        columns = {
            row["column_name"]: row["is_nullable"]
            for row in connection.execute(
                text(
                    "SELECT column_name, is_nullable FROM information_schema.columns "
                    "WHERE table_name = 'knowledge_bases'"
                )
            ).mappings()
        }

    assert columns["structured_index_error"] == "YES"
    assert columns["structured_index_requested_at"] == "YES"
    assert columns["structured_index_started_at"] == "YES"
    assert {"queued", "indexing"} <= set(StructuredKnowledgeIndexStatus)


@pytest.mark.no_db
def test_auto_reindex_is_disabled_in_tests() -> None:
    assert get_settings().structured_index_auto_enabled is False
