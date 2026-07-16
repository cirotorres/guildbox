"""Testes de integração da gestão de canais (Fase 1).

Cobrem o CRUD, o isolamento Multi-Tenant (uma empresa nunca vê/toca canais de
outra), o limite de plano (BR-013) e o bloqueio de canais fora do MVP.
"""

from fastapi.testclient import TestClient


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
    assert body["external_account_id"] is None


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


def test_basic_plan_limits_instagram_to_one(client: TestClient) -> None:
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
    # BR-013: Basic permite 1 Instagram. PlanLimitError = 409.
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
