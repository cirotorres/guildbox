"""Testes de integração da gestão de empresa e equipe (Fase 1).

Cobrem edição da empresa, o fluxo de convite de Operator ponta a ponta, as
permissões (Owner vs Operator — BR-005/006) e o isolamento Multi-Tenant.

O e-mail não é enviado de verdade: sem RESEND_API_KEY o sistema usa o
ConsoleEmailSender (sem rede). O token do convite é lido direto do banco, como
o link faria pelo e-mail.
"""

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine


def _signup(client: TestClient, *, email: str, company: str) -> dict:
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
    return resp.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _token_from_db(email: str) -> str:
    """Lê o token do convite pendente diretamente do banco (o e-mail faria isso)."""
    with engine.begin() as conn:
        return conn.execute(
            text("SELECT token FROM invitations WHERE email = :e"), {"e": email}
        ).scalar_one()


# --- Empresa -------------------------------------------------------------


def test_get_and_update_company(client: TestClient) -> None:
    token = _signup(client, email="a@x.com", company="Loja A")["access_token"]

    got = client.get("/api/v1/companies/me", headers=_auth(token))
    assert got.status_code == 200
    assert got.json()["name"] == "Loja A"

    updated = client.patch(
        "/api/v1/companies/me", json={"name": "Loja Nova"}, headers=_auth(token)
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Loja Nova"

    # Persiste.
    assert client.get("/api/v1/companies/me", headers=_auth(token)).json()["name"] == "Loja Nova"


# --- Convites ------------------------------------------------------------


def test_owner_can_invite_operator(client: TestClient) -> None:
    token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    resp = client.post(
        "/api/v1/companies/invitations",
        json={"email": "novo@x.com"},
        headers=_auth(token),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "novo@x.com"
    assert body["status"] == "pending"
    # O token nunca é exposto pela API.
    assert "token" not in body


def test_cannot_invite_existing_user_email(client: TestClient) -> None:
    token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    resp = client.post(
        "/api/v1/companies/invitations",
        json={"email": "owner@x.com"},  # já é usuário
        headers=_auth(token),
    )
    assert resp.status_code == 409


def test_cannot_duplicate_pending_invitation(client: TestClient) -> None:
    token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    first = client.post(
        "/api/v1/companies/invitations",
        json={"email": "novo@x.com"},
        headers=_auth(token),
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/companies/invitations",
        json={"email": "novo@x.com"},
        headers=_auth(token),
    )
    assert second.status_code == 409


def test_full_invitation_acceptance_flow(client: TestClient) -> None:
    signup = _signup(client, email="owner@x.com", company="Loja A")
    owner_token = signup["access_token"]
    company_id = signup["company"]["id"]

    client.post(
        "/api/v1/companies/invitations",
        json={"email": "novo@x.com"},
        headers=_auth(owner_token),
    )
    invite_token = _token_from_db("novo@x.com")

    # O convidado consulta o convite (público).
    info = client.get(f"/api/v1/auth/invitation?token={invite_token}")
    assert info.status_code == 200
    assert info.json()["email"] == "novo@x.com"
    assert info.json()["company_name"] == "Loja A"

    # Aceita e já vem logado, como operator, na mesma empresa.
    accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "Colaborador", "password": "operatorpass"},
    )
    assert accept.status_code == 201
    new_user = accept.json()["user"]
    assert new_user["role"] == "operator"
    assert new_user["company_id"] == company_id
    assert accept.json()["access_token"]

    # O convidado consegue logar depois.
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "novo@x.com", "password": "operatorpass"},
    )
    assert login.status_code == 200

    # O convite não pode ser reutilizado.
    reuse = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "Outro", "password": "operatorpass"},
    )
    assert reuse.status_code == 400


def test_accept_with_invalid_token_is_rejected(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": "nao-existe", "name": "X", "password": "operatorpass"},
    )
    assert resp.status_code == 400


def test_revoked_invitation_cannot_be_accepted(client: TestClient) -> None:
    owner_token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    created = client.post(
        "/api/v1/companies/invitations",
        json={"email": "novo@x.com"},
        headers=_auth(owner_token),
    ).json()
    invite_token = _token_from_db("novo@x.com")

    revoke = client.delete(
        f"/api/v1/companies/invitations/{created['id']}", headers=_auth(owner_token)
    )
    assert revoke.status_code == 204

    accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "X", "password": "operatorpass"},
    )
    assert accept.status_code == 400


# --- Permissões (Owner vs Operator) --------------------------------------


def _invite_and_accept_operator(client: TestClient, owner_token: str, email: str) -> str:
    """Cria um Operator via fluxo real e devolve o token de acesso dele."""
    client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    invite_token = _token_from_db(email)
    accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "name": "Op", "password": "operatorpass"},
    )
    return accept.json()["access_token"]


def test_operator_cannot_invite(client: TestClient) -> None:
    owner_token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    operator_token = _invite_and_accept_operator(client, owner_token, "op@x.com")

    resp = client.post(
        "/api/v1/companies/invitations",
        json={"email": "mais_um@x.com"},
        headers=_auth(operator_token),
    )
    # BR-006: Operator não gerencia usuários. require_owner → 403.
    assert resp.status_code == 403


def test_operator_cannot_edit_company(client: TestClient) -> None:
    owner_token = _signup(client, email="owner@x.com", company="Loja A")["access_token"]
    operator_token = _invite_and_accept_operator(client, owner_token, "op@x.com")

    resp = client.patch(
        "/api/v1/companies/me", json={"name": "Hackeado"}, headers=_auth(operator_token)
    )
    assert resp.status_code == 403


# --- Gestão de usuários --------------------------------------------------


def test_owner_lists_and_removes_operator(client: TestClient) -> None:
    signup = _signup(client, email="owner@x.com", company="Loja A")
    owner_token = signup["access_token"]
    _invite_and_accept_operator(client, owner_token, "op@x.com")

    users = client.get("/api/v1/companies/users", headers=_auth(owner_token))
    assert users.status_code == 200
    assert len(users.json()) == 2  # owner + operator

    operator = next(u for u in users.json() if u["role"] == "operator")
    removed = client.delete(
        f"/api/v1/companies/users/{operator['id']}", headers=_auth(owner_token)
    )
    assert removed.status_code == 204

    after = client.get("/api/v1/companies/users", headers=_auth(owner_token))
    assert len(after.json()) == 1


def test_owner_cannot_remove_self(client: TestClient) -> None:
    signup = _signup(client, email="owner@x.com", company="Loja A")
    owner_token = signup["access_token"]
    owner_id = signup["user"]["id"]

    resp = client.delete(
        f"/api/v1/companies/users/{owner_id}", headers=_auth(owner_token)
    )
    # Owner nunca é removível (BR-002) e ninguém se remove.
    assert resp.status_code == 403


def test_cannot_remove_user_of_another_company(client: TestClient) -> None:
    token_a = _signup(client, email="a@x.com", company="Loja A")["access_token"]
    signup_b = _signup(client, email="b@x.com", company="Loja B")
    user_b_id = signup_b["user"]["id"]

    resp = client.delete(
        f"/api/v1/companies/users/{user_b_id}", headers=_auth(token_a)
    )
    # Isolamento: A não enxerga usuários de B → 404.
    assert resp.status_code == 404
