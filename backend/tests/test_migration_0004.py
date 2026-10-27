"""Migration da spec 0004 (CA-1b): rascunhos legados excedentes são arquivados."""

import json
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine

BACKEND_DIR = Path(__file__).resolve().parents[1]
BEFORE_0004 = "68a3dc740060"


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def _signup(client: TestClient, email: str, company: str) -> tuple[str, str]:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    company_id = client.get("/api/v1/companies/me", headers=headers).json()["id"]
    base_id = client.post(
        "/api/v1/knowledge/bases", json={"name": "Geral"}, headers=headers
    ).json()["id"]
    return company_id, base_id


def _run(connection, company_id: str, base_id: str, status: str, updated_at: str) -> str:
    run_id = str(uuid.uuid4())
    connection.execute(
        text(
            "INSERT INTO knowledge_onboarding_runs (id, company_id, knowledge_base_id, "
            "template_code, template_version, status, answers, completion_score, updated_at) "
            "VALUES (:id, :company, :base, 'default_business_v2', 2, :status, "
            "CAST(:answers AS jsonb), 0, CAST(:updated AS timestamptz))"
        ),
        {
            "id": run_id,
            "company": company_id,
            "base": base_id,
            "status": status,
            "answers": json.dumps({}),
            "updated": updated_at,
        },
    )
    return run_id


@pytest.mark.migration
def test_legacy_drafts_are_archived_before_index(client: TestClient) -> None:
    company_a, base_a = _signup(client, "a@example.com", "Loja A")
    company_b, base_b = _signup(client, "b@example.com", "Loja B")
    config = _alembic_config()
    engine.dispose()
    try:
        command.downgrade(config, BEFORE_0004)
        with engine.begin() as connection:
            old_draft = _run(connection, company_a, base_a, "draft", "2026-09-01T10:00:00Z")
            newest = _run(connection, company_a, base_a, "ready_to_publish", "2026-09-03T10:00:00Z")
            middle = _run(connection, company_a, base_a, "draft", "2026-09-02T10:00:00Z")
            published = _run(connection, company_a, base_a, "published", "2026-09-04T10:00:00Z")
            only_b = _run(connection, company_b, base_b, "draft", "2026-09-01T10:00:00Z")

        command.upgrade(config, "head")

        with engine.begin() as connection:
            statuses = dict(
                connection.execute(
                    text("SELECT CAST(id AS text), status FROM knowledge_onboarding_runs")
                ).all()
            )
            index = connection.execute(
                text(
                    "SELECT count(*) FROM pg_indexes "
                    "WHERE indexname = 'uq_onboarding_runs_one_draft_per_company'"
                )
            ).scalar_one()
        assert statuses[newest] == "ready_to_publish"
        assert statuses[old_draft] == statuses[middle] == "archived"
        assert statuses[published] == "published"
        assert statuses[only_b] == "draft"
        assert index == 1
        command.check(config)
    finally:
        command.upgrade(config, "head")
        engine.dispose()
