"""Políticas e FAQ estruturadas dentro das Knowledge Bases."""

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str, company: str) -> dict:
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
    return response.json()


def _create_base(client: TestClient, token: str, name: str = "Geral") -> dict:
    response = client.post(
        "/api/v1/knowledge/bases",
        json={"name": name, "description": "Conhecimento da empresa."},
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _create_policy(
    client: TestClient,
    token: str,
    base_id: str,
    *,
    title: str = "Cancelamento",
    content: str = "Cancelamentos com 24h de antecedência não têm custo.",
    priority: int = 100,
):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/policies",
        json={
            "title": title,
            "content": content,
            "category": "cancellation",
            "priority": priority,
        },
        headers=_auth(token),
    )


def _create_faq(
    client: TestClient,
    token: str,
    base_id: str,
    *,
    question: str = "Qual é o horário de atendimento?",
    answer: str = "Atendemos de segunda a sexta, das 8h às 18h.",
):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/faqs",
        json={"question": question, "answer": answer},
        headers=_auth(token),
    )


def _invite_operator(client: TestClient, owner_token: str) -> str:
    email = "operator@example.com"
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    with engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": invitation_token,
            "name": "Operador",
            "password": "operatorpass",
        },
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def _base(client: TestClient, token: str, base_id: str) -> dict:
    return client.get(
        f"/api/v1/knowledge/bases/{base_id}", headers=_auth(token)
    ).json()


def test_owner_creates_lists_and_updates_ordered_policies(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    assert knowledge_base["content_version"] == 1

    lower_priority = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="Política secundária",
        priority=200,
    )
    higher_priority = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="Política principal",
        content="Reagendamentos são aceitos com 12h de antecedência.",
        priority=10,
    )
    assert lower_priority.status_code == higher_priority.status_code == 201
    assert _base(client, token, knowledge_base["id"])["content_version"] == 3

    listed = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()] == [
        "Política principal",
        "Política secundária",
    ]

    updated = client.patch(
        f"/api/v1/knowledge/policies/{higher_priority.json()['id']}",
        json={"content": "Reagendamentos e trocas de horário com 12h de antecedência."},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert "trocas" in updated.json()["content"]
    assert _base(client, token, knowledge_base["id"])["content_version"] == 4


def test_no_op_update_does_not_increment_content_version(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    policy = _create_policy(client, token, knowledge_base["id"]).json()
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2

    response = client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"title": policy["title"], "priority": policy["priority"]},
        headers=_auth(token),
    )
    assert response.status_code == 200
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2


def test_owner_creates_lists_and_updates_faq(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    faq = _create_faq(client, token, knowledge_base["id"])
    assert faq.status_code == 201
    assert faq.json()["status"] == "active"

    fetched = client.get(
        f"/api/v1/knowledge/faqs/{faq.json()['id']}", headers=_auth(token)
    )
    assert fetched.status_code == 200
    updated = client.patch(
        f"/api/v1/knowledge/faqs/{faq.json()['id']}",
        json={"answer": "Atendemos nos dias úteis, das 8h às 18h."},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["answer"].startswith("Atendemos nos dias úteis")
    assert len(client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json()) == 1


def test_categories_remain_separate(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    _create_policy(client, token, knowledge_base["id"])
    _create_faq(client, token, knowledge_base["id"])

    policies = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(token),
    ).json()
    faqs = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json()
    assert len(policies) == len(faqs) == 1
    assert "content" in policies[0] and "question" not in policies[0]
    assert "question" in faqs[0] and "content" not in faqs[0]


def test_archived_items_are_filtered_and_can_be_restored(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    faq = _create_faq(client, token, knowledge_base["id"]).json()

    archived = client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200
    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json() == []
    including_archived = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs?include_archived=true",
        headers=_auth(token),
    ).json()
    assert including_archived[0]["status"] == "archived"

    restored = client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"status": "active"},
        headers=_auth(token),
    )
    assert restored.status_code == 200


def test_operator_can_read_but_cannot_mutate_content(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    knowledge_base = _create_base(client, owner_token)
    policy = _create_policy(client, owner_token, knowledge_base["id"]).json()
    operator_token = _invite_operator(client, owner_token)

    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(operator_token),
    ).status_code == 200
    assert _create_faq(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert _create_policy(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"priority": 1},
        headers=_auth(operator_token),
    ).status_code == 403


def test_structured_knowledge_is_isolated_between_companies(
    client: TestClient,
) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    signup_b = _signup(client, "b@example.com", "Loja B")
    token_a = signup_a["access_token"]
    token_b = signup_b["access_token"]
    base_a = _create_base(client, token_a)
    policy_a = _create_policy(client, token_a, base_a["id"]).json()

    assert client.get(
        f"/api/v1/knowledge/policies/{policy_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert client.get(
        f"/api/v1/knowledge/bases/{base_a['id']}/policies", headers=_auth(token_b)
    ).status_code == 404
    assert _create_faq(client, token_b, base_a["id"]).status_code == 404


def test_archived_base_rejects_content_mutations(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    policy = _create_policy(client, token, knowledge_base["id"]).json()
    archived = client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200

    assert _create_faq(client, token, knowledge_base["id"]).status_code == 409
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"priority": 5},
        headers=_auth(token),
    ).status_code == 409


def test_structured_content_validation(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    invalid_policy = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="   ",
        priority=1001,
    )
    assert invalid_policy.status_code == 422
    faq = _create_faq(client, token, knowledge_base["id"]).json()
    assert client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"answer": None},
        headers=_auth(token),
    ).status_code == 422
    assert client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={},
        headers=_auth(token),
    ).status_code == 422
