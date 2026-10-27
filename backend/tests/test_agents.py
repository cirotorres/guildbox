"""Testes do núcleo de Funcionários Virtuais (BR-016..024, BR-030..032).

Cobrem CRUD, limites de plano, isolamento multi-tenant, permissões e a garantia
de apenas um Agent ativo por Channel.
"""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.agents import service as agent_service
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


def _create_channel(client: TestClient, token: str, name: str = "Instagram") -> dict:
    response = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": name},
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _agent_payload(channel_id: str, name: str = "Recepcionista") -> dict:
    return {
        "channel_id": channel_id,
        "name": name,
        "objective": "Recepcionar clientes e identificar suas necessidades.",
        "personality": "Atenciosa, objetiva e cordial.",
        "communication_tone": "Profissional e acolhedor",
        "behavior_rules": ["Nunca inventar preços", "Encaminhar dúvidas ao humano"],
        "timezone": "America/Fortaleza",
        "weekly_schedule": {
            "monday": [
                {"start": "08:00:00", "end": "12:00:00"},
                {"start": "13:00:00", "end": "18:00:00"},
            ]
        },
        "outside_hours_behavior": "automatic_reply",
        "outside_hours_message": "Retornaremos no próximo horário comercial.",
    }


def _create_agent(
    client: TestClient, token: str, channel_id: str, name: str = "Recepcionista"
) -> dict:
    response = client.post(
        "/api/v1/agents",
        json=_agent_payload(channel_id, name),
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _invite_and_accept_operator(
    client: TestClient, owner_token: str, email: str = "op@x.com"
) -> str:
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    with engine.begin() as connection:
        invite_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"), {"email": email}
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "Operador", "password": "operatorpass"},
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def test_owner_creates_lists_gets_and_updates_agent(client: TestClient) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    channel = _create_channel(client, token)

    created = _create_agent(client, token, channel["id"])
    assert created["company_id"] == signup["company"]["id"]
    assert created["channel_id"] == channel["id"]
    assert created["status"] == "paused"
    assert created["timezone"] == "America/Fortaleza"
    assert created["weekly_schedule"]["monday"][0]["start"] == "08:00:00"
    assert created["appointments_enabled"] is False

    listed = client.get(f"/api/v1/agents?channel_id={channel['id']}", headers=_auth(token))
    assert listed.status_code == 200
    assert [agent["id"] for agent in listed.json()] == [created["id"]]

    fetched = client.get(f"/api/v1/agents/{created['id']}", headers=_auth(token))
    assert fetched.status_code == 200

    updated = client.patch(
        f"/api/v1/agents/{created['id']}",
        json={
            "name": "Consultora",
            "communication_tone": "Consultivo",
            "appointments_enabled": True,
        },
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Consultora"
    assert updated.json()["communication_tone"] == "Consultivo"
    assert updated.json()["appointments_enabled"] is True


def test_agent_requires_owned_channel(client: TestClient) -> None:
    signup_a = _signup(client, "a@x.com", "Loja A")
    signup_b = _signup(client, "b@x.com", "Loja B")
    channel_b = _create_channel(client, signup_b["access_token"])

    response = client.post(
        "/api/v1/agents",
        json=_agent_payload(channel_b["id"]),
        headers=_auth(signup_a["access_token"]),
    )
    assert response.status_code == 404


def test_agents_are_isolated_between_companies(client: TestClient) -> None:
    signup_a = _signup(client, "a@x.com", "Loja A")
    signup_b = _signup(client, "b@x.com", "Loja B")
    channel_a = _create_channel(client, signup_a["access_token"])
    agent_a = _create_agent(client, signup_a["access_token"], channel_a["id"])

    token_b = signup_b["access_token"]
    assert client.get("/api/v1/agents", headers=_auth(token_b)).json() == []
    fetched = client.get(f"/api/v1/agents/{agent_a['id']}", headers=_auth(token_b))
    assert fetched.status_code == 404
    activated = client.post(f"/api/v1/agents/{agent_a['id']}/activate", headers=_auth(token_b))
    assert activated.status_code == 404


def test_plan_limits_are_disabled_during_manual_validation(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    channel = _create_channel(client, token)
    _create_agent(client, token, channel["id"])

    second = client.post(
        "/api/v1/agents",
        json=_agent_payload(channel["id"], "Segundo"),
        headers=_auth(token),
    )
    assert second.status_code == 201


def test_basic_plan_agent_limit_can_be_reenabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        agent_service,
        "get_settings",
        lambda: SimpleNamespace(plan_limits_enabled=True),
    )
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    channel = _create_channel(client, token)
    _create_agent(client, token, channel["id"])

    second = client.post(
        "/api/v1/agents",
        json=_agent_payload(channel["id"], "Segundo"),
        headers=_auth(token),
    )
    assert second.status_code == 409


def test_activating_agent_pauses_previous_agent_on_pro(client: TestClient) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE companies SET plan = 'pro' WHERE id = :id"),
            {"id": signup["company"]["id"]},
        )
    channel = _create_channel(client, token)
    first = _create_agent(client, token, channel["id"], "Primeiro")
    second = _create_agent(client, token, channel["id"], "Segundo")

    first_active = client.post(f"/api/v1/agents/{first['id']}/activate", headers=_auth(token))
    assert first_active.status_code == 200
    assert first_active.json()["status"] == "active"

    second_active = client.post(f"/api/v1/agents/{second['id']}/activate", headers=_auth(token))
    assert second_active.status_code == 200
    assert second_active.json()["status"] == "active"
    first_after = client.get(f"/api/v1/agents/{first['id']}", headers=_auth(token))
    assert first_after.json()["status"] == "paused"


def test_owner_moves_paused_agent_to_another_channel(client: TestClient) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    instagram = _create_channel(client, token, "Instagram")
    whatsapp = _create_channel(client, token, "WhatsApp")
    agent = _create_agent(client, token, instagram["id"])

    moved = client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"channel_id": whatsapp["id"]},
        headers=_auth(token),
    )

    assert moved.status_code == 200
    assert moved.json()["channel_id"] == whatsapp["id"]
    assert moved.json()["config_version"] == agent["config_version"] + 1


def test_active_agent_cannot_move_to_channel_with_active_agent(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    instagram = _create_channel(client, token, "Instagram")
    whatsapp = _create_channel(client, token, "WhatsApp")
    first = _create_agent(client, token, instagram["id"], "Primeiro")
    second = _create_agent(client, token, whatsapp["id"], "Segundo")
    first_active = client.post(
        f"/api/v1/agents/{first['id']}/activate", headers=_auth(token)
    )
    second_active = client.post(
        f"/api/v1/agents/{second['id']}/activate", headers=_auth(token)
    )
    assert first_active.status_code == 200
    assert second_active.status_code == 200

    moved = client.patch(
        f"/api/v1/agents/{first['id']}",
        json={"channel_id": whatsapp["id"]},
        headers=_auth(token),
    )

    assert moved.status_code == 409
    assert "Pause" in moved.json()["detail"]


def test_operator_can_read_activate_and_pause_but_cannot_manage_config(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    owner_token = signup["access_token"]
    channel = _create_channel(client, owner_token)
    agent = _create_agent(client, owner_token, channel["id"])
    operator_token = _invite_and_accept_operator(client, owner_token)

    assert client.get("/api/v1/agents", headers=_auth(operator_token)).status_code == 200
    activated = client.post(f"/api/v1/agents/{agent['id']}/activate", headers=_auth(operator_token))
    assert activated.status_code == 200
    assert activated.json()["status"] == "active"
    paused = client.post(f"/api/v1/agents/{agent['id']}/pause", headers=_auth(operator_token))
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    create = client.post(
        "/api/v1/agents",
        json=_agent_payload(channel["id"], "Outro"),
        headers=_auth(operator_token),
    )
    update = client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"name": "Alterado"},
        headers=_auth(operator_token),
    )
    delete = client.delete(f"/api/v1/agents/{agent['id']}", headers=_auth(operator_token))
    assert create.status_code == 403
    assert update.status_code == 403
    assert delete.status_code == 403


def test_owner_deletes_agent(client: TestClient) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    channel = _create_channel(client, token)
    agent = _create_agent(client, token, channel["id"])

    deleted = client.delete(f"/api/v1/agents/{agent['id']}", headers=_auth(token))
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/agents/{agent['id']}", headers=_auth(token)).status_code == 404


def test_rejects_invalid_availability_configuration(client: TestClient) -> None:
    signup = _signup(client, "owner@x.com", "Loja A")
    token = signup["access_token"]
    channel = _create_channel(client, token)

    invalid_timezone = _agent_payload(channel["id"])
    invalid_timezone["timezone"] = "Fortaleza/Invalid"
    response = client.post("/api/v1/agents", json=invalid_timezone, headers=_auth(token))
    assert response.status_code == 422

    overlapping = _agent_payload(channel["id"])
    overlapping["weekly_schedule"] = {
        "monday": [
            {"start": "08:00:00", "end": "12:00:00"},
            {"start": "11:00:00", "end": "15:00:00"},
        ]
    }
    response = client.post("/api/v1/agents", json=overlapping, headers=_auth(token))
    assert response.status_code == 422

    missing_message = _agent_payload(channel["id"])
    missing_message["outside_hours_message"] = None
    response = client.post("/api/v1/agents", json=missing_message, headers=_auth(token))
    assert response.status_code == 422


# --- Comportamento e refinamento do Agent (spec 0003 §4) -----------------

BEHAVIOR_FIELDS = {
    "emoji_usage": "none",
    "disclosure": "Sou a assistente virtual da Loja A.",
    "handoff_rules": ["cliente irritado", "pedido de reembolso"],
    "forbidden_topics": ["política"],
    "never_promise": ["resultado garantido"],
    "profile_extra_context": "Atendo somente a unidade Aldeota.",
    "profile_excluded_fields": ["address", "reference_point"],
}


def test_create_agent_accepts_behavior_fields(client: TestClient) -> None:
    token = _signup(client, "owner@x.com", "Loja A")["access_token"]
    channel = _create_channel(client, token)

    created = client.post(
        "/api/v1/agents",
        json={**_agent_payload(channel["id"]), **BEHAVIOR_FIELDS},
        headers=_auth(token),
    )

    assert created.status_code == 201
    body = created.json()
    for field, value in BEHAVIOR_FIELDS.items():
        assert body[field] == value, field
    fetched = client.get(f"/api/v1/agents/{body['id']}", headers=_auth(token)).json()
    assert fetched["never_promise"] == ["resultado garantido"]


def test_agent_behavior_fields_have_defaults(client: TestClient) -> None:
    token = _signup(client, "owner@x.com", "Loja A")["access_token"]
    channel = _create_channel(client, token)

    body = _create_agent(client, token, channel["id"])

    assert body["emoji_usage"] == "few"
    assert body["disclosure"] is None
    assert body["handoff_rules"] == []
    assert body["forbidden_topics"] == []
    assert body["never_promise"] == []
    assert body["profile_extra_context"] is None
    assert body["profile_excluded_fields"] == []


def test_patch_updates_behavior_fields_and_bumps_version(client: TestClient) -> None:
    token = _signup(client, "owner@x.com", "Loja A")["access_token"]
    channel = _create_channel(client, token)
    agent = _create_agent(client, token, channel["id"])

    updated = client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"emoji_usage": "moderate", "handoff_rules": ["  cliente pede gerente  "]},
        headers=_auth(token),
    )

    assert updated.status_code == 200
    assert updated.json()["emoji_usage"] == "moderate"
    assert updated.json()["handoff_rules"] == ["cliente pede gerente"]
    assert updated.json()["config_version"] == agent["config_version"] + 1


def test_patch_rejects_unknown_profile_field_422(client: TestClient) -> None:
    token = _signup(client, "owner@x.com", "Loja A")["access_token"]
    channel = _create_channel(client, token)
    agent = _create_agent(client, token, channel["id"])

    response = client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"profile_excluded_fields": ["campo_inexistente"]},
        headers=_auth(token),
    )

    assert response.status_code == 422


def test_behavior_fields_validate_limits(client: TestClient) -> None:
    token = _signup(client, "owner@x.com", "Loja A")["access_token"]
    channel = _create_channel(client, token)
    agent = _create_agent(client, token, channel["id"])

    for payload in (
        {"emoji_usage": "many"},
        {"disclosure": "x" * 601},
        {"profile_extra_context": "x" * 1501},
        {"handoff_rules": ["x" * 301]},
        {"never_promise": [f"item {index}" for index in range(31)]},
        {"handoff_rules": None},
    ):
        response = client.patch(
            f"/api/v1/agents/{agent['id']}", json=payload, headers=_auth(token)
        )
        assert response.status_code == 422, payload
