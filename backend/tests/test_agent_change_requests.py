"""Fluxo de aprovação das alterações propostas por Operators (BR-007/008/051)."""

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


def _setup_agent(client: TestClient, owner_token: str) -> dict:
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
            "objective": "Recepcionar clientes.",
            "personality": "Atenciosa e objetiva.",
            "communication_tone": "Profissional",
            "timezone": "America/Fortaleza",
        },
        headers=_auth(owner_token),
    )
    assert agent.status_code == 201
    return agent.json()


def _invite_operator(
    client: TestClient, owner_token: str, email: str = "operator@example.com"
) -> str:
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    with engine.begin() as connection:
        invite_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "Operador", "password": "operatorpass"},
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def _propose(
    client: TestClient, operator_token: str, agent_id: str, changes: dict
):
    return client.post(
        f"/api/v1/agents/{agent_id}/change-requests",
        json={"changes": changes},
        headers=_auth(operator_token),
    )


def test_operator_proposal_does_not_change_published_agent(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    proposed = _propose(
        client,
        operator_token,
        agent["id"],
        {"name": "Consultora", "communication_tone": "Consultivo"},
    )
    assert proposed.status_code == 201
    request = proposed.json()
    assert request["status"] == "pending"
    assert request["requested_by_name"] == "Operador"
    assert request["base_config_version"] == 1
    assert request["proposed_changes"] == {
        "name": "Consultora",
        "communication_tone": "Consultivo",
    }

    published = client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(owner_token)
    ).json()
    assert published["name"] == "Recepcionista"
    assert published["communication_tone"] == "Profissional"
    assert published["config_version"] == 1

    owner_list = client.get(
        "/api/v1/agents/change-requests", headers=_auth(owner_token)
    )
    operator_list = client.get(
        "/api/v1/agents/change-requests", headers=_auth(operator_token)
    )
    assert [item["id"] for item in owner_list.json()] == [request["id"]]
    assert [item["id"] for item in operator_list.json()] == [request["id"]]


def test_owner_approval_publishes_proposal_and_records_review(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)
    request = _propose(
        client, operator_token, agent["id"], {"name": "Consultora"}
    ).json()

    approved = client.post(
        f"/api/v1/agents/change-requests/{request['id']}/approve",
        json={"note": "Alteração validada."},
        headers=_auth(owner_token),
    )
    assert approved.status_code == 200
    reviewed = approved.json()
    assert reviewed["status"] == "approved"
    assert reviewed["reviewed_by_name"] == "Dono"
    assert reviewed["review_note"] == "Alteração validada."
    assert reviewed["reviewed_at"] is not None

    published = client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(owner_token)
    ).json()
    assert published["name"] == "Consultora"
    assert published["config_version"] == 2

    reviewed_again = client.post(
        f"/api/v1/agents/change-requests/{request['id']}/approve",
        json={},
        headers=_auth(owner_token),
    )
    assert reviewed_again.status_code == 409


def test_rejection_requires_reason_and_keeps_agent_unchanged(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)
    request = _propose(
        client, operator_token, agent["id"], {"name": "Nome inadequado"}
    ).json()

    without_reason = client.post(
        f"/api/v1/agents/change-requests/{request['id']}/reject",
        json={},
        headers=_auth(owner_token),
    )
    assert without_reason.status_code == 400

    rejected = client.post(
        f"/api/v1/agents/change-requests/{request['id']}/reject",
        json={"note": "Manter o nome atual."},
        headers=_auth(owner_token),
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Manter o nome atual."

    published = client.get(
        f"/api/v1/agents/{agent['id']}", headers=_auth(owner_token)
    ).json()
    assert published["name"] == "Recepcionista"
    assert published["config_version"] == 1


def test_stale_proposal_cannot_overwrite_new_owner_configuration(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)
    request = _propose(
        client, operator_token, agent["id"], {"name": "Proposta antiga"}
    ).json()

    owner_update = client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"objective": "Objetivo revisado pelo proprietário."},
        headers=_auth(owner_token),
    )
    assert owner_update.status_code == 200
    assert owner_update.json()["config_version"] == 2

    approval = client.post(
        f"/api/v1/agents/change-requests/{request['id']}/approve",
        json={},
        headers=_auth(owner_token),
    )
    assert approval.status_code == 409

    still_pending = client.get(
        f"/api/v1/agents/change-requests/{request['id']}",
        headers=_auth(owner_token),
    )
    assert still_pending.json()["status"] == "pending"


def test_only_one_pending_proposal_per_agent(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    first = _propose(client, operator_token, agent["id"], {"name": "Primeira"})
    assert first.status_code == 201
    second = _propose(client, operator_token, agent["id"], {"name": "Segunda"})
    assert second.status_code == 409

    rejected = client.post(
        f"/api/v1/agents/change-requests/{first.json()['id']}/reject",
        json={"note": "Abrir espaço para nova proposta."},
        headers=_auth(owner_token),
    )
    assert rejected.status_code == 200
    assert (
        _propose(client, operator_token, agent["id"], {"name": "Segunda"}).status_code
        == 201
    )


def test_permissions_and_tenant_isolation_for_change_requests(
    client: TestClient,
) -> None:
    signup_a = _signup(client, "owner-a@example.com", "Loja A")
    signup_b = _signup(client, "owner-b@example.com", "Loja B")
    owner_a = signup_a["access_token"]
    owner_b = signup_b["access_token"]
    agent = _setup_agent(client, owner_a)
    operator_a = _invite_operator(client, owner_a, "operator-a@example.com")
    request = _propose(client, operator_a, agent["id"], {"name": "Consultora"})
    assert request.status_code == 201
    request_id = request.json()["id"]

    owner_cannot_propose = _propose(client, owner_a, agent["id"], {"name": "X"})
    assert owner_cannot_propose.status_code == 403
    operator_cannot_approve = client.post(
        f"/api/v1/agents/change-requests/{request_id}/approve",
        json={},
        headers=_auth(operator_a),
    )
    assert operator_cannot_approve.status_code == 403

    assert client.get(
        f"/api/v1/agents/change-requests/{request_id}", headers=_auth(owner_b)
    ).status_code == 404
    assert client.post(
        f"/api/v1/agents/change-requests/{request_id}/approve",
        json={},
        headers=_auth(owner_b),
    ).status_code == 404


def test_proposed_configuration_is_validated_before_creation(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    empty = client.post(
        f"/api/v1/agents/{agent['id']}/change-requests",
        json={"changes": {}},
        headers=_auth(operator_token),
    )
    assert empty.status_code == 422

    invalid = _propose(
        client,
        operator_token,
        agent["id"],
        {"outside_hours_behavior": "automatic_reply"},
    )
    assert invalid.status_code == 400


def test_change_request_applies_behavior_fields(client: TestClient) -> None:
    owner_token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)
    changes = {
        "emoji_usage": "none",
        "disclosure": "Sou a assistente virtual.",
        "handoff_rules": ["cliente irritado"],
        "forbidden_topics": ["concorrentes"],
        "never_promise": ["desconto"],
        "profile_extra_context": "Atendo a unidade Centro.",
        "profile_excluded_fields": ["holidays"],
    }

    proposed = _propose(client, operator_token, agent["id"], changes)
    assert proposed.status_code == 201
    assert proposed.json()["proposed_changes"] == changes
    approved = client.post(
        f"/api/v1/agents/change-requests/{proposed.json()['id']}/approve",
        json={},
        headers=_auth(owner_token),
    )

    assert approved.status_code == 200
    published = client.get(f"/api/v1/agents/{agent['id']}", headers=_auth(owner_token)).json()
    for field, value in changes.items():
        assert published[field] == value, field


def test_change_request_rejects_unknown_profile_field(client: TestClient) -> None:
    owner_token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    agent = _setup_agent(client, owner_token)
    operator_token = _invite_operator(client, owner_token)

    response = _propose(
        client, operator_token, agent["id"], {"profile_excluded_fields": ["inexistente"]}
    )

    assert response.status_code == 422
