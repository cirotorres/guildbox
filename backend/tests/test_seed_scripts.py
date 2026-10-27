"""Seeds de demo contra o banco de teste (spec 0003, T11)."""

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(f"script_{name}", SCRIPTS_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _signup(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Barbearia",
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_barbershop_seed_creates_profile_and_policies(client: TestClient) -> None:
    token = _signup(client, "demo@example.com")
    seed = _script("seed_barbershop_knowledge_demo")

    first = seed.seed("demo@example.com", seed.DEFAULT_BASE_NAME, link_agents=True)
    second = seed.seed("demo@example.com", seed.DEFAULT_BASE_NAME, link_agents=True)

    profile = client.get(
        "/api/v1/companies/me/profile", headers={"Authorization": f"Bearer {token}"}
    ).json()
    assert profile["public_name"] == "Barbearia Vintage"
    assert profile["address"].startswith("Rua das Acácias, 128")
    assert "PIX" in profile["payment_methods"]
    assert profile["completion"] >= 85
    with engine.begin() as connection:
        policies = connection.execute(
            text(
                "SELECT p.category, k.status FROM customer_policies p "
                "JOIN knowledge k ON k.id = p.knowledge_id ORDER BY p.priority"
            )
        ).all()
        kinds = set(connection.execute(text("SELECT DISTINCT kind FROM knowledge")).scalars())
        primary = connection.execute(
            text("SELECT name FROM knowledge_bases WHERE is_primary")
        ).scalars().all()
    assert [tuple(row) for row in policies] == [
        ("delay", "active"),
        ("payment", "active"),
        ("other", "active"),
    ]
    assert kinds == {"policy", "faq", "product", "service"}
    assert primary == [seed.DEFAULT_BASE_NAME]
    assert first["policies"] == 3
    assert second["changed_items"] == 0


def test_barbershop_seed_archives_legacy_instruction_policies(client: TestClient) -> None:
    _signup(client, "demo@example.com")
    seed = _script("seed_barbershop_knowledge_demo")
    result = seed.seed("demo@example.com", seed.DEFAULT_BASE_NAME, link_agents=False)
    with engine.begin() as connection:
        knowledge_id = connection.execute(
            text(
                "INSERT INTO knowledge (id, company_id, knowledge_base_id, kind, status) "
                "VALUES (gen_random_uuid(), :company, :base, 'policy', 'active') RETURNING id"
            ),
            {"company": result["company_id"], "base": result["knowledge_base_id"]},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO customer_policies (knowledge_id, title, content, category, priority) "
                "VALUES (:id, 'Tom de atendimento', 'Responda de forma cordial.', 'other', 10)"
            ),
            {"id": knowledge_id},
        )

    seed.seed("demo@example.com", seed.DEFAULT_BASE_NAME, link_agents=False)

    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT status FROM knowledge WHERE id = :id"), {"id": knowledge_id}
        ).scalar_one() == "archived"
