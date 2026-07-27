"""Fundação de Knowledge Bases e associação explícita com Agents."""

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


def _create_agent(client: TestClient, owner_token: str) -> dict:
    channel = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram"},
        headers=_auth(owner_token),
    )
    assert channel.status_code == 201
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel.json()["id"],
            "name": "Recepcionista",
            "objective": "Atender clientes.",
            "personality": "Atenciosa.",
            "communication_tone": "Profissional",
        },
        headers=_auth(owner_token),
    )
    assert agent.status_code == 201
    return agent.json()


def _create_base(
    client: TestClient,
    owner_token: str,
    name: str = "Conhecimento Geral",
    description: str | None = "Informações compartilhadas da empresa.",
) -> dict:
    response = client.post(
        "/api/v1/knowledge/bases",
        json={"name": name, "description": description},
        headers=_auth(owner_token),
    )
    assert response.status_code == 201
    return response.json()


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


def _replace_bases(
    client: TestClient, token: str, agent_id: str, base_ids: list[str]
):
    return client.put(
        f"/api/v1/agents/{agent_id}/knowledge-bases",
        json={"knowledge_base_ids": base_ids},
        headers=_auth(token),
    )


def test_owner_manages_and_lists_knowledge_bases(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    created = _create_base(client, token)
    assert created["company_id"] == signup["company"]["id"]
    assert created["status"] == "active"

    fetched = client.get(
        f"/api/v1/knowledge/bases/{created['id']}", headers=_auth(token)
    )
    assert fetched.status_code == 200

    updated = client.patch(
        f"/api/v1/knowledge/bases/{created['id']}",
        json={"name": "Base Geral", "description": "Conteúdo comum."},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Base Geral"
    assert [item["id"] for item in client.get(
        "/api/v1/knowledge/bases", headers=_auth(token)
    ).json()] == [created["id"]]


def test_name_is_unique_per_company_ignoring_case(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    _create_base(client, token, "Catálogo")
    duplicate = client.post(
        "/api/v1/knowledge/bases",
        json={"name": "catálogo"},
        headers=_auth(token),
    )
    assert duplicate.status_code == 409


def test_operator_can_read_but_cannot_manage_bases(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    knowledge_base = _create_base(client, owner_token)
    agent = _create_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    assert client.get(
        "/api/v1/knowledge/bases", headers=_auth(operator_token)
    ).status_code == 200
    assert client.post(
        "/api/v1/knowledge/bases",
        json={"name": "Não autorizado"},
        headers=_auth(operator_token),
    ).status_code == 403
    assert client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"name": "Não autorizado"},
        headers=_auth(operator_token),
    ).status_code == 403
    assert _replace_bases(
        client, operator_token, agent["id"], [knowledge_base["id"]]
    ).status_code == 403


def test_bases_and_associations_are_isolated_by_company(client: TestClient) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    signup_b = _signup(client, "b@example.com", "Loja B")
    token_a = signup_a["access_token"]
    token_b = signup_b["access_token"]
    base_a = _create_base(client, token_a)
    agent_b = _create_agent(client, token_b)

    assert client.get(
        "/api/v1/knowledge/bases", headers=_auth(token_b)
    ).json() == []
    assert client.get(
        f"/api/v1/knowledge/bases/{base_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert _replace_bases(
        client, token_b, agent_b["id"], [base_a["id"]]
    ).status_code == 404


def test_owner_associates_bases_and_agent_version_is_idempotent(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    agent = _create_agent(client, token)
    general = _create_base(client, token, "Geral")
    catalog = _create_base(client, token, "Catálogo")

    associated = _replace_bases(
        client, token, agent["id"], [general["id"], catalog["id"]]
    )
    assert associated.status_code == 200
    assert {item["id"] for item in associated.json()} == {
        general["id"],
        catalog["id"],
    }
    agent_after = client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(token)
    ).json()
    assert agent_after["config_version"] == 2

    repeated = _replace_bases(
        client, token, agent["id"], [catalog["id"], general["id"]]
    )
    assert repeated.status_code == 200
    unchanged = client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(token)
    ).json()
    assert unchanged["config_version"] == 2


def test_same_base_can_be_shared_by_multiple_agents(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE companies SET plan = 'pro' WHERE id = :company_id"),
            {"company_id": signup["company"]["id"]},
        )
    first_agent = _create_agent(client, token)
    second_agent = _create_agent(client, token)
    shared_base = _create_base(client, token)

    assert _replace_bases(
        client, token, first_agent["id"], [shared_base["id"]]
    ).status_code == 200
    assert _replace_bases(
        client, token, second_agent["id"], [shared_base["id"]]
    ).status_code == 200
    for agent in (first_agent, second_agent):
        associated = client.get(
            f"/api/v1/agents/{agent['id']}/knowledge-bases",
            headers=_auth(token),
        ).json()
        assert [item["id"] for item in associated] == [shared_base["id"]]


def test_associated_base_must_be_detached_before_archiving(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    agent = _create_agent(client, token)
    knowledge_base = _create_base(client, token)
    assert _replace_bases(
        client, token, agent["id"], [knowledge_base["id"]]
    ).status_code == 200

    blocked = client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert blocked.status_code == 409

    assert _replace_bases(client, token, agent["id"], []).status_code == 200
    archived = client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200
    assert client.get(
        "/api/v1/knowledge/bases", headers=_auth(token)
    ).json() == []
    all_bases = client.get(
        "/api/v1/knowledge/bases?include_archived=true", headers=_auth(token)
    ).json()
    assert all_bases[0]["status"] == "archived"


def test_operator_proposes_bases_and_owner_approval_publishes_them(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _create_agent(client, owner_token)
    knowledge_base = _create_base(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    proposal = client.post(
        f"/api/v1/agents/{agent['id']}/change-requests",
        json={"changes": {"knowledge_base_ids": [knowledge_base["id"]]}},
        headers=_auth(operator_token),
    )
    assert proposal.status_code == 201
    assert client.get(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        headers=_auth(owner_token),
    ).json() == []

    approved = client.post(
        f"/api/v1/agents/change-requests/{proposal.json()['id']}/approve",
        json={"note": "Base validada."},
        headers=_auth(owner_token),
    )
    assert approved.status_code == 200
    associated = client.get(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        headers=_auth(owner_token),
    ).json()
    assert [item["id"] for item in associated] == [knowledge_base["id"]]
    assert client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(owner_token)
    ).json()["config_version"] == 2


def test_stale_or_unavailable_base_proposal_cannot_be_approved(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _create_agent(client, owner_token)
    proposed_base = _create_base(client, owner_token, "Proposta")
    operator_token = _invite_operator(client, owner_token)
    proposal = client.post(
        f"/api/v1/agents/{agent['id']}/change-requests",
        json={"changes": {"knowledge_base_ids": [proposed_base["id"]]}},
        headers=_auth(operator_token),
    ).json()

    archived = client.patch(
        f"/api/v1/knowledge/bases/{proposed_base['id']}",
        json={"status": "archived"},
        headers=_auth(owner_token),
    )
    assert archived.status_code == 200
    approval = client.post(
        f"/api/v1/agents/change-requests/{proposal['id']}/approve",
        json={},
        headers=_auth(owner_token),
    )
    assert approval.status_code == 409
