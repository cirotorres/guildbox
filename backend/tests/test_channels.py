"""Testes de integração da gestão de canais (Fase 1).

Cobrem o CRUD, o isolamento Multi-Tenant (uma empresa nunca vê/toca canais de
outra), o limite de plano (BR-013) e o bloqueio de canais fora do MVP.
"""

import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.channels import connections
from app.channels import service as channel_service
from app.channels.adapters.zernio_connections import ZernioHealth
from app.channels.models import Channel
from app.companies.models import Company


def _signup_and_token(client: TestClient, *, email: str, company: str) -> str:
    """Cria uma empresa+owner e devolve o token de acesso.

    Cada empresa usa um email distinto (email é único global) — assim os
    testes de isolamento operam sobre tenants diferentes.
    """
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert resp.status_code == 201
    return resp.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_create_instagram_channel(client: TestClient) -> None:
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    resp = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram da Loja"},
        headers=_auth(token),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["type"] == "instagram"
    assert body["name"] == "Instagram da Loja"
    # Canal nasce inativo e sem conta externa conectada.
    assert body["is_active"] is False
    assert "external_account_id" not in body
    assert "zernio_profile_id" not in body
    assert body["is_linked"] is False


def test_create_channel_requires_authentication(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "X"},
    )
    assert resp.status_code == 401


def test_whatsapp_is_blocked_in_mvp(client: TestClient) -> None:
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    resp = client.post(
        "/api/v1/channels",
        json={"type": "whatsapp", "name": "WhatsApp da Loja"},
        headers=_auth(token),
    )
    # DomainError padrão = 400: WhatsApp é Fase 2.
    assert resp.status_code == 400


def test_plan_limits_are_disabled_during_manual_validation(client: TestClient) -> None:
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    first = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Primeiro"},
        headers=_auth(token),
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Segundo"},
        headers=_auth(token),
    )
    assert second.status_code == 201


def test_basic_plan_limit_can_be_reenabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        channel_service,
        "get_settings",
        lambda: SimpleNamespace(plan_limits_enabled=True),
    )
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    first = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Primeiro"},
        headers=_auth(token),
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Segundo"},
        headers=_auth(token),
    )
    assert second.status_code == 409


def test_list_returns_only_own_channels(client: TestClient) -> None:
    token_a = _signup_and_token(client, email="a@x.com", company="Loja A")
    token_b = _signup_and_token(client, email="b@x.com", company="Loja B")

    client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Canal da A"},
        headers=_auth(token_a),
    )

    list_b = client.get("/api/v1/channels", headers=_auth(token_b))
    assert list_b.status_code == 200
    assert list_b.json() == []

    list_a = client.get("/api/v1/channels", headers=_auth(token_a))
    assert len(list_a.json()) == 1
    assert list_a.json()[0]["name"] == "Canal da A"


def test_cannot_access_channel_of_another_company(client: TestClient) -> None:
    token_a = _signup_and_token(client, email="a@x.com", company="Loja A")
    token_b = _signup_and_token(client, email="b@x.com", company="Loja B")

    created = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Canal da A"},
        headers=_auth(token_a),
    ).json()

    # Empresa B tenta ler o canal da empresa A → 404 (isolamento).
    resp = client.get(f"/api/v1/channels/{created['id']}", headers=_auth(token_b))
    assert resp.status_code == 404


def test_update_renames_and_toggles_active(client: TestClient) -> None:
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    created = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Antigo"},
        headers=_auth(token),
    ).json()

    resp = client.patch(
        f"/api/v1/channels/{created['id']}",
        json={"name": "Novo", "is_active": True},
        headers=_auth(token),
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Novo"
    assert resp.json()["is_active"] is True

    # A alteração persiste.
    fetched = client.get(f"/api/v1/channels/{created['id']}", headers=_auth(token))
    assert fetched.json()["name"] == "Novo"
    assert fetched.json()["is_active"] is True


def test_delete_removes_channel(client: TestClient) -> None:
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    created = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Descartável"},
        headers=_auth(token),
    ).json()

    resp = client.delete(f"/api/v1/channels/{created['id']}", headers=_auth(token))
    assert resp.status_code == 204

    fetched = client.get(f"/api/v1/channels/{created['id']}", headers=_auth(token))
    assert fetched.status_code == 404


class _FakeConnectionsAdapter:
    disconnected: list[str] = []
    profiles_created: list[str] = []

    def ensure_profile(self, *, company_id: str, company_name: str) -> str:
        assert company_id
        assert company_name
        profile_id = f"profile-{company_id}"
        self.profiles_created.append(profile_id)
        return profile_id

    def connect_url(self, *, platform: str, profile_id: str, redirect_url: str) -> str:
        assert platform == "instagram"
        assert profile_id.startswith("profile-")
        assert "channel_id=" in redirect_url
        return "https://zernio.test/oauth/authorize"

    def account_health(self, account_id: str) -> ZernioHealth:
        assert account_id == "account-test-001"
        return ZernioHealth(
            status="healthy",
            token_valid=True,
            needs_reconnect=False,
            can_post=True,
            can_fetch_analytics=True,
        )

    def disconnect(self, account_id: str) -> None:
        self.disconnected.append(account_id)


def _connection_settings():
    return SimpleNamespace(
        zernio_connect_callback_url="https://api.test/api/v1/channels/zernio/callback",
    )


def test_owner_starts_connection_checks_health_and_disconnects(
    client: TestClient, db_session, monkeypatch
) -> None:
    _FakeConnectionsAdapter.disconnected = []
    _FakeConnectionsAdapter.profiles_created = []
    fake = _FakeConnectionsAdapter()
    monkeypatch.setattr(connections, "_adapter", lambda: fake)
    monkeypatch.setattr(connections, "get_settings", _connection_settings)
    token = _signup_and_token(client, email="a@x.com", company="Loja A")
    created = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram"},
        headers=_auth(token),
    ).json()
    company = db_session.scalar(select(Company))
    company.zernio_profile_id = "profile-stale-from-old-key"
    db_session.commit()

    started = client.post(
        f"/api/v1/channels/{created['id']}/connection",
        headers=_auth(token),
    )

    assert started.status_code == 200
    assert started.json() == {
        "authorization_url": "https://zernio.test/oauth/authorize",
        "connection_status": "pending",
    }
    db_session.refresh(company)
    assert company.zernio_profile_id != "profile-stale-from-old-key"
    assert _FakeConnectionsAdapter.profiles_created == [
        f"profile-{company.id}"
    ]
    channel = db_session.get(Channel, uuid.UUID(created["id"]))
    channel.external_account_id = "account-test-001"
    channel.connection_status = "connected"
    db_session.commit()

    health = client.post(
        f"/api/v1/channels/{created['id']}/connection/health",
        headers=_auth(token),
    )
    assert health.status_code == 200
    assert health.json()["health_status"] == "healthy"
    assert health.json()["can_post"] is True

    disconnected = client.post(
        f"/api/v1/channels/{created['id']}/connection/disconnect",
        json={"confirmation": "DESCONECTAR"},
        headers=_auth(token),
    )
    assert disconnected.status_code == 200
    assert disconnected.json()["connection_status"] == "disconnected"
    assert disconnected.json()["is_linked"] is False
    assert _FakeConnectionsAdapter.disconnected == ["account-test-001"]


def test_two_companies_start_connections_with_distinct_profiles(
    client: TestClient, db_session, monkeypatch
) -> None:
    _FakeConnectionsAdapter.profiles_created = []
    fake = _FakeConnectionsAdapter()
    monkeypatch.setattr(connections, "_adapter", lambda: fake)
    monkeypatch.setattr(connections, "get_settings", _connection_settings)
    tokens = (
        _signup_and_token(client, email="first@x.com", company="Loja A"),
        _signup_and_token(client, email="second@x.com", company="Loja B"),
    )

    for token, name in zip(tokens, ("Instagram A", "Instagram B"), strict=True):
        created = client.post(
            "/api/v1/channels",
            json={"type": "instagram", "name": name},
            headers=_auth(token),
        ).json()
        started = client.post(
            f"/api/v1/channels/{created['id']}/connection",
            headers=_auth(token),
        )
        assert started.status_code == 200

    profile_ids = {company.zernio_profile_id for company in db_session.scalars(select(Company))}
    assert len(profile_ids) == 2
    assert None not in profile_ids
    assert len(_FakeConnectionsAdapter.profiles_created) == 2


def test_company_cannot_start_two_pending_instagram_connections(
    client: TestClient, monkeypatch
) -> None:
    fake = _FakeConnectionsAdapter()
    monkeypatch.setattr(connections, "_adapter", lambda: fake)
    monkeypatch.setattr(connections, "get_settings", _connection_settings)
    token = _signup_and_token(client, email="pending@x.com", company="Loja A")

    channel_ids: list[str] = []
    for name in ("Instagram principal", "Instagram extra"):
        channel_ids.append(
            client.post(
                "/api/v1/channels",
                json={"type": "instagram", "name": name},
                headers=_auth(token),
            ).json()["id"]
        )

    first = client.post(
        f"/api/v1/channels/{channel_ids[0]}/connection",
        headers=_auth(token),
    )
    second = client.post(
        f"/api/v1/channels/{channel_ids[1]}/connection",
        headers=_auth(token),
    )

    assert first.status_code == 200
    assert second.status_code == 400
    assert "conexão Instagram em andamento" in second.json()["detail"]


def test_connect_callback_strips_provider_parameters(client: TestClient) -> None:
    channel_id = uuid.uuid4()
    response = client.get(
        "/api/v1/channels/zernio/callback",
        params={
            "channel_id": str(channel_id),
            "profileId": "must-not-leak",
            "accountId": "must-not-leak",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith(f"/app/canais/{channel_id}?connection=returned")
    assert "must-not-leak" not in response.headers["location"]
