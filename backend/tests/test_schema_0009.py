"""Schema da spec 0009: tabela morta de templates removida; rascunhos da agenda ficam."""

import pytest
from sqlalchemy import text

from app.core.database import engine


@pytest.mark.no_db
def test_templates_table_absent() -> None:
    with engine.connect() as connection:
        tables = set(
            connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
        )
        run_columns = set(
            connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'knowledge_onboarding_runs'"
                )
            ).scalars()
        )

    assert "knowledge_onboarding_templates" not in tables
    assert "template_id" not in run_columns
    assert {"template_code", "template_version"} <= run_columns
    assert "appointment_drafts" in tables
