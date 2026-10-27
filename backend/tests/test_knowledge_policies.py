"""Políticas visíveis ao cliente (spec 0003): substituem as Regras da Empresa."""

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine
from app.knowledge.models import KnowledgeKind


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str, company: str) -> str:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _create_base(client: TestClient, token: str, name: str = "Geral") -> dict:
    response = client.post(
        "/api/v1/knowledge/bases", json={"name": name}, headers=_auth(token)
    )
    assert response.status_code == 201
    return response.json()


def _create_policy(client: TestClient, token: str, base_id: str, **overrides):
    payload = {
        "title": "Cancelamento",
        "content": "Cancelamentos com até 24h de antecedência não têm custo.",
        "category": "cancellation",
        "priority": 100,
        **overrides,
    }
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/policies", json=payload, headers=_auth(token)
    )


def test_owner_creates_lists_and_updates_policies_ordered_by_priority(
    client: TestClient,
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")
    base = _create_base(client, token)

    late = _create_policy(
        client, token, base["id"], title="Atrasos", category="delay", priority=200
    )
    cancellation = _create_policy(client, token, base["id"], priority=10)
    exchange = _create_policy(
        client, token, base["id"], title="Trocas", category="exchange_return", priority=10
    )

    assert late.status_code == cancellation.status_code == exchange.status_code == 201
    created = cancellation.json()
    assert created["category"] == "cancellation"
    assert created["content"].startswith("Cancelamentos")
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT kind FROM knowledge WHERE id = :id"), {"id": created["id"]}
        ).scalar_one() == "policy"
        assert connection.execute(
            text("SELECT count(*) FROM customer_policies WHERE knowledge_id = :id"),
            {"id": created["id"]},
        ).scalar_one() == 1

    listed = client.get(
        f"/api/v1/knowledge/bases/{base['id']}/policies", headers=_auth(token)
    )
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()] == ["Cancelamento", "Trocas", "Atrasos"]

    updated = client.patch(
        f"/api/v1/knowledge/policies/{late.json()['id']}",
        json={"content": "Atrasos acima de 15 minutos podem exigir reagendamento.", "priority": 1},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["priority"] == 1
    fetched = client.get(
        f"/api/v1/knowledge/policies/{late.json()['id']}", headers=_auth(token)
    )
    assert fetched.status_code == 200
    assert fetched.json()["content"].startswith("Atrasos acima")


def test_policy_archive_and_restore(client: TestClient) -> None:
    token = _signup(client, "owner@example.com", "Loja A")
    base = _create_base(client, token)
    policy = _create_policy(client, token, base["id"]).json()

    archived = client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200
    assert client.get(
        f"/api/v1/knowledge/bases/{base['id']}/policies", headers=_auth(token)
    ).json() == []
    with_archived = client.get(
        f"/api/v1/knowledge/bases/{base['id']}/policies?include_archived=true",
        headers=_auth(token),
    ).json()
    assert with_archived[0]["status"] == "archived"

    restored = client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"status": "active"},
        headers=_auth(token),
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"


def test_archived_base_rejects_policy_mutations(client: TestClient) -> None:
    token = _signup(client, "owner@example.com", "Loja A")
    base = _create_base(client, token)
    policy = _create_policy(client, token, base["id"]).json()
    assert client.patch(
        f"/api/v1/knowledge/bases/{base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    ).status_code == 200

    assert _create_policy(client, token, base["id"]).status_code == 409
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"priority": 5},
        headers=_auth(token),
    ).status_code == 409


def test_policies_are_tenant_isolated(client: TestClient) -> None:
    token_a = _signup(client, "a@example.com", "Loja A")
    token_b = _signup(client, "b@example.com", "Loja B")
    base_a = _create_base(client, token_a)
    policy_a = _create_policy(client, token_a, base_a["id"]).json()

    assert client.get(
        f"/api/v1/knowledge/policies/{policy_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy_a['id']}",
        json={"priority": 1},
        headers=_auth(token_b),
    ).status_code == 404
    assert client.get(
        f"/api/v1/knowledge/bases/{base_a['id']}/policies", headers=_auth(token_b)
    ).status_code == 404
    assert _create_policy(client, token_b, base_a["id"]).status_code == 404


def test_policy_validation(client: TestClient) -> None:
    token = _signup(client, "owner@example.com", "Loja A")
    base = _create_base(client, token)

    assert _create_policy(client, token, base["id"], title="   ").status_code == 422
    assert _create_policy(client, token, base["id"], category="refund").status_code == 422
    assert _create_policy(client, token, base["id"], priority=1001).status_code == 422
    assert _create_policy(client, token, base["id"], content="x" * 5001).status_code == 422
    policy = _create_policy(client, token, base["id"]).json()
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}", json={}, headers=_auth(token)
    ).status_code == 422


def test_rules_routes_are_gone(client: TestClient) -> None:
    token = _signup(client, "owner@example.com", "Loja A")
    base = _create_base(client, token)

    created = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/rules",
        json={"title": "Regra", "instruction": "Instrução", "priority": 1},
        headers=_auth(token),
    )
    listed = client.get(f"/api/v1/knowledge/bases/{base['id']}/rules", headers=_auth(token))
    fetched = client.get(
        "/api/v1/knowledge/rules/00000000-0000-0000-0000-000000000000", headers=_auth(token)
    )

    assert created.status_code == listed.status_code == fetched.status_code == 404
    assert "COMPANY_RULE" not in KnowledgeKind.__members__
