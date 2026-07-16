"""Testes de integração do fluxo de autenticação (Fase 1)."""

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine

SIGNUP_PAYLOAD = {
    "company_name": "Barbearia do Zé",
    "owner_name": "Zé",
    "email": "ze@barbearia.com",
    "password": "supersecret",
}


def test_signup_creates_company_and_owner(client: TestClient) -> None:
    resp = client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    assert resp.status_code == 201

    body = resp.json()
    assert body["company"]["name"] == "Barbearia do Zé"
    assert body["company"]["plan"] == "basic"
    assert body["user"]["email"] == "ze@barbearia.com"
    assert body["user"]["role"] == "owner"
    assert body["access_token"]
    # A senha (hash inclusive) nunca deve vazar na resposta.
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]


def test_signup_rejects_duplicate_email(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    resp = client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    assert resp.status_code == 409


def test_login_returns_token(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    resp = client.post(
        "/api/v1/auth/login",
        data={"username": SIGNUP_PAYLOAD["email"], "password": SIGNUP_PAYLOAD["password"]},
    )
    assert resp.status_code == 200
    assert resp.json()["token_type"] == "bearer"
    assert resp.json()["access_token"]


def test_login_wrong_password_is_rejected(client: TestClient) -> None:
    client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD)
    resp = client.post(
        "/api/v1/auth/login",
        data={"username": SIGNUP_PAYLOAD["email"], "password": "wrong-password"},
    )
    assert resp.status_code == 401


def test_me_returns_authenticated_user(client: TestClient) -> None:
    token = client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD).json()["access_token"]
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == SIGNUP_PAYLOAD["email"]


def test_me_requires_authentication(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_me_rejects_invalid_token(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


def test_second_owner_in_same_company_is_blocked(client: TestClient) -> None:
    """BR-002: garantido pelo índice único parcial no banco.

    Insere um segundo owner na MESMA empresa diretamente via SQL e espera a
    violação de constraint (o signup normal sempre cria empresas distintas).
    """
    import psycopg
    from psycopg.errors import UniqueViolation

    body = client.post("/api/v1/auth/signup", json=SIGNUP_PAYLOAD).json()
    company_id = body["company"]["id"]

    raised = False
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (id, company_id, name, email, password_hash, role,"
                    " created_at, updated_at) VALUES (gen_random_uuid(), :cid, 'Outro',"
                    " 'outro@x.com', 'x', 'owner', now(), now())"
                ),
                {"cid": company_id},
            )
    except Exception as exc:  # noqa: BLE001
        raised = isinstance(getattr(exc, "orig", exc), (UniqueViolation, psycopg.IntegrityError))
    assert raised, "esperava violação de unicidade para 2º owner"
