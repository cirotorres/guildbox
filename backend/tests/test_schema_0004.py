"""Schema da spec 0004: runs de onboarding no escopo da Company."""

import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.no_db
def test_runs_columns_and_draft_index() -> None:
    with engine.connect() as connection:
        columns = {
            row["column_name"]: row["is_nullable"]
            for row in connection.execute(
                text(
                    "SELECT column_name, is_nullable FROM information_schema.columns "
                    "WHERE table_name = 'knowledge_onboarding_runs'"
                )
            ).mappings()
        }
        definition = connection.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE indexname = 'uq_onboarding_runs_one_draft_per_company'"
            )
        ).scalar_one()

    assert columns["knowledge_base_id"] == "YES"
    assert columns["published_base_id"] == "YES"
    assert columns["agent_behavior_applied_at"] == "YES"
    assert "UNIQUE" in definition
    assert "draft" in definition and "ready_to_publish" in definition
