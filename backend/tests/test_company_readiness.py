"""Prontidão da operação (spec 0007 §1, CA-1..CA-4)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.agents.models import Agent
from app.channels.models import Channel
from app.core.database import engine
from app.knowledge.models import KnowledgeBase

FULL_PROFILE = {
    "public_name": "Barbearia Vintage",
    "segment": "barbearia",
    "short_description": "Cuidados masculinos.",
    "main_offers": ["Corte"],
    "address": "Rua A, 1",
    "service_hours": "9h às 18h",
    "payment_methods": ["PIX"],
}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str = "owner@example.com", company: str = "Loja A") -> str:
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


def _readiness(client: TestClient, token: str) -> dict:
    response = client.get("/api/v1/companies/me/readiness", headers=_auth(token))
    assert response.status_code == 200
    return response.json()


def _steps(readiness: dict) -> dict[str, dict]:
    return {step["code"]: step for step in readiness["steps"]}


def _channel(client: TestClient, token: str, db_session, *, connected: bool, active: bool):
    channel = client.post(
        "/api/v1/channels", json={"type": "instagram", "name": "Instagram"}, headers=_auth(token)
    ).json()
    model = db_session.get(Channel, uuid.UUID(channel["id"]))
    model.connection_status = "connected" if connected else "disconnected"
    model.external_username = "loja"
    model.is_active = active
    db_session.commit()
    return channel


def _agent(client: TestClient, token: str, channel_id: str, **extra) -> dict:
    response = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel_id,
            "name": "Atendente",
            "objective": "Atender.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
            **extra,
        },
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def test_new_company_is_incomplete_with_channel_as_next_step(client: TestClient) -> None:
    token = _signup(client)

    readiness = _readiness(client, token)

    assert readiness["score"] == 0
    assert readiness["level"] == "incomplete"
    assert readiness["next_step_code"] == "channel_connected"
    assert [step["code"] for step in readiness["steps"]] == [
        "channel_connected",
        "company_profile",
        "offers",
        "agent_created",
        "playground_tested",
        "agent_active",
        "knowledge_indexed",
    ]
    assert {step["status"] for step in readiness["steps"]} == {"pending"}
    assert _steps(readiness)["company_profile"]["href"] == "/app/conhecimento/onboarding"


def test_complete_scenario_scores_100(client: TestClient, db_session) -> None:
    token = _signup(client)
    channel = _channel(client, token, db_session, connected=True, active=True)
    client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token))
    agent = _agent(client, token, channel["id"])
    primary = db_session.scalar(select(KnowledgeBase).where(KnowledgeBase.is_primary.is_(True)))
    client.post(
        f"/api/v1/knowledge/bases/{primary.id}/services",
        json={"name": "Corte", "price_mode": "fixed", "price_amount": "45.00"},
        headers=_auth(token),
    )
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO ai_usage_records (id, company_id, agent_id, origin, status, "
                "provider, model, started_at) VALUES (gen_random_uuid(), :company, :agent, "
                "'playground', 'succeeded', 'fake', 'fake', now())"
            ),
            {"company": agent["company_id"], "agent": agent["id"]},
        )
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_status = 'ready', "
                "structured_index_version = content_version"
            )
        )
    assert client.post(
        f"/api/v1/agents/{agent['id']}/activate", headers=_auth(token)
    ).status_code == 200

    readiness = _readiness(client, token)

    assert {code: step["status"] for code, step in _steps(readiness).items()} == {
        "channel_connected": "done",
        "company_profile": "done",
        "offers": "done",
        "agent_created": "done",
        "playground_tested": "done",
        "agent_active": "done",
        "knowledge_indexed": "done",
    }
    assert readiness["score"] == 100
    assert readiness["level"] == "ready"
    assert readiness["next_step_code"] is None
    assert _steps(readiness)["channel_connected"]["detail"] == "Instagram @loja conectado"
    assert _steps(readiness)["offers"]["detail"] == "1 serviço, 0 produtos"
    assert _steps(readiness)["playground_tested"]["href"] == (
        f"/app/funcionarios/{agent['id']}/playground"
    )


def test_attention_states(client: TestClient, db_session) -> None:
    token = _signup(client)
    channel = _channel(client, token, db_session, connected=False, active=True)
    client.put(
        "/api/v1/companies/me/profile",
        json={"public_name": "Loja", "segment": "varejo", "short_description": "Loja de bairro."},
        headers=_auth(token),
    )
    agent = _agent(client, token, channel["id"])
    db_session.get(Agent, uuid.UUID(agent["id"])).status = "active"
    db_session.commit()

    steps = _steps(_readiness(client, token))

    assert steps["agent_active"]["status"] == "attention"
    # Base principal criada com o Agent e ainda não indexada.
    assert steps["knowledge_indexed"]["status"] == "attention"
    assert steps["company_profile"]["status"] == "attention"
    assert steps["company_profile"]["detail"].startswith("Perfil 40% preenchido: faltam")
    assert "endereço" in steps["company_profile"]["detail"]
    assert "horário de atendimento" in steps["company_profile"]["detail"]
    assert steps["channel_connected"]["status"] == "pending"


def test_connected_but_inactive_channel_and_agent_without_base(
    client: TestClient, db_session
) -> None:
    token = _signup(client)
    channel = _channel(client, token, db_session, connected=True, active=False)
    _agent(client, token, channel["id"], knowledge_base_ids=[])

    steps = _steps(_readiness(client, token))

    assert steps["channel_connected"]["status"] == "attention"
    assert steps["agent_created"]["status"] == "attention"
    assert steps["offers"]["status"] == "pending"


def test_failed_index_makes_step_pending(client: TestClient) -> None:
    token = _signup(client)
    client.post("/api/v1/knowledge/bases", json={"name": "Geral"}, headers=_auth(token))
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_status = 'failed', "
                "structured_index_error = 'provedor indisponível'"
            )
        )

    step = _steps(_readiness(client, token))["knowledge_indexed"]

    assert step["status"] == "pending"
    assert "provedor indisponível" in step["detail"]


def test_operator_reads_and_tenant_isolation(client: TestClient, db_session) -> None:
    token_a = _signup(client, "a@example.com", "Loja A")
    token_b = _signup(client, "b@example.com", "Loja B")
    _channel(client, token_a, db_session, connected=True, active=True)
    client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token_a))
    client.post(
        "/api/v1/companies/invitations", json={"email": "op@example.com"}, headers=_auth(token_b)
    )
    with engine.begin() as connection:
        invitation = connection.execute(
            text("SELECT token FROM invitations WHERE email = 'op@example.com'")
        ).scalar_one()
    operator_token = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invitation, "name": "Operador", "password": "operatorpass"},
    ).json()["access_token"]

    readiness_b = _readiness(client, operator_token)

    assert readiness_b["score"] == 0
    assert {step["status"] for step in readiness_b["steps"]} == {"pending"}
    assert _readiness(client, token_a)["score"] == 15 + 25 + 15
