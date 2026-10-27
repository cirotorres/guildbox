"""Sugestões para o Funcionário a partir do Perfil (spec 0004 §4, CA-6)."""

from fastapi.testclient import TestClient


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


def test_suggestions_use_profile_fields(client: TestClient) -> None:
    token = _signup(client)
    client.put(
        "/api/v1/companies/me/profile",
        json={
            "public_name": "Barbearia Vintage",
            "segment": "barbearia",
            "main_offers": ["Corte", "Barba", "Hidratação", "Pomadas"],
        },
        headers=_auth(token),
    )

    response = client.get("/api/v1/agents/suggestions", headers=_auth(token))

    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert "Barbearia Vintage" in body["objective"]
    for offer in ("Corte", "Barba", "Hidratação"):
        assert offer in body["objective"]
    assert "Pomadas" not in body["objective"]
    assert "barbearia" in body["personality"]
    assert "Barbearia Vintage" in body["disclosure"]
    assert body["name_examples"]
    assert all(len(name) <= 255 for name in body["name_examples"])


def test_suggestions_are_deterministic(client: TestClient) -> None:
    token = _signup(client)
    client.put(
        "/api/v1/companies/me/profile",
        json={"public_name": "Loja", "main_offers": ["Camisetas"]},
        headers=_auth(token),
    )

    first = client.get("/api/v1/agents/suggestions", headers=_auth(token)).json()
    second = client.get("/api/v1/agents/suggestions", headers=_auth(token)).json()

    assert first == second


def test_suggestions_unavailable_with_empty_profile(client: TestClient) -> None:
    token = _signup(client)

    response = client.get("/api/v1/agents/suggestions", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["available"] is False
