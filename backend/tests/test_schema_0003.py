"""Schema aditivo da spec 0003: Perfil, Políticas, Base principal e Agent."""

import pytest
from sqlalchemy import text

from app.core.database import engine


def _columns(table: str) -> dict[str, dict[str, str]]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT column_name, is_nullable, data_type "
                "FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :table"
            ),
            {"table": table},
        ).mappings()
        return {row["column_name"]: dict(row) for row in rows}


@pytest.mark.no_db
def test_tables_and_columns_exist() -> None:
    profile = _columns("company_profiles")
    assert {
        "company_id",
        "public_name",
        "segment",
        "short_description",
        "main_offers",
        "differentiators",
        "not_served",
        "address",
        "reference_point",
        "service_hours",
        "holidays",
        "payment_methods",
        "parking_or_access",
        "official_contacts",
        "content_version",
        "created_at",
        "updated_at",
    } <= set(profile)

    assert {"knowledge_id", "title", "content", "category", "priority"} <= set(
        _columns("customer_policies")
    )

    agents = _columns("agents")
    assert {
        "emoji_usage",
        "disclosure",
        "handoff_rules",
        "forbidden_topics",
        "never_promise",
        "profile_extra_context",
        "profile_excluded_fields",
    } <= set(agents)

    assert "is_primary" in _columns("knowledge_bases")

    embeddings = _columns("structured_knowledge_embeddings")
    assert embeddings["id"]["is_nullable"] == "NO"
    assert embeddings["knowledge_id"]["is_nullable"] == "YES"


@pytest.mark.no_db
def test_structured_embeddings_primary_key_is_own_id() -> None:
    with engine.connect() as connection:
        primary_key = connection.execute(
            text(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = 'structured_knowledge_embeddings'::regclass "
                "AND i.indisprimary"
            )
        ).scalars().all()
    assert primary_key == ["id"]


@pytest.mark.no_db
def test_primary_base_is_unique_per_company() -> None:
    with engine.connect() as connection:
        definition = connection.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE indexname = 'uq_knowledge_bases_primary_per_company'"
            )
        ).scalar_one()
    assert "UNIQUE" in definition
    assert "is_primary" in definition
