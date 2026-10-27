"""Perfil da Empresa (spec 0003): leitura, edição, completude e isolamento."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.companies import profile as company_profile
from app.core.database import engine

FULL_PROFILE = {
    "public_name": "Barbearia Vintage",
    "segment": "barbearia",
    "short_description": "Barbearia especializada em cuidados masculinos.",
    "main_offers": ["Corte", "Barba"],
    "differentiators": ["Atendimento com hora marcada"],
    "not_served": ["atendimento domiciliar"],
    "address": "Rua das Flores, 100",
    "reference_point": "Ao lado da padaria",
    "service_hours": "Segunda a sábado, das 9h às 19h",
    "holidays": "Fechado em feriados nacionais",
    "payment_methods": ["PIX", "Cartão"],
    "parking_or_access": "Estacionamento na rua",
    "official_contacts": ["WhatsApp (85) 99999-0000"],
}


def _signup(client: TestClient, *, email: str, company: str) -> str:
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


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _operator_token(client: TestClient, owner_token: str) -> str:
    email = "operator@example.com"
    assert (
        client.post(
            "/api/v1/companies/invitations", json={"email": email}, headers=_auth(owner_token)
        ).status_code
        == 201
    )
    with engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"), {"email": email}
        ).scalar_one()
    response = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invitation_token, "name": "Operador", "password": "operatorpass"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_profile_is_created_empty_on_first_read(client: TestClient) -> None:
    token = _signup(client, email="owner@example.com", company="Loja A")

    response = client.get("/api/v1/companies/me/profile", headers=_auth(token))

    assert response.status_code == 200
    body = response.json()
    for field in company_profile.PROFILE_FIELDS:
        assert body[field] in (None, []), field
    assert body["completion"] == 0
    assert body["content_version"] == 1
    with engine.begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM company_profiles")).scalar_one() == 1


def test_owner_updates_profile_and_bumps_version_once(client: TestClient) -> None:
    token = _signup(client, email="owner@example.com", company="Loja A")

    first = client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token))
    same = client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token))

    assert first.status_code == 200
    assert first.json()["content_version"] == 2
    assert first.json()["public_name"] == "Barbearia Vintage"
    assert first.json()["payment_methods"] == ["PIX", "Cartão"]
    assert first.json()["completion"] == 100
    assert same.status_code == 200
    assert same.json()["content_version"] == 2


def test_put_replaces_profile_and_clears_omitted_fields(client: TestClient) -> None:
    token = _signup(client, email="owner@example.com", company="Loja A")
    client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token))

    response = client.put(
        "/api/v1/companies/me/profile",
        json={"public_name": "  Barbearia Nova  ", "main_offers": ["Corte", "  "]},
        headers=_auth(token),
    )

    body = response.json()
    assert response.status_code == 200
    assert body["public_name"] == "Barbearia Nova"
    assert body["main_offers"] == ["Corte"]
    assert body["address"] is None
    assert body["payment_methods"] == []
    assert body["content_version"] == 3


def test_profile_rejects_values_above_limits(client: TestClient) -> None:
    token = _signup(client, email="owner@example.com", company="Loja A")

    too_long = client.put(
        "/api/v1/companies/me/profile",
        json={"short_description": "x" * 801},
        headers=_auth(token),
    )
    too_many = client.put(
        "/api/v1/companies/me/profile",
        json={"main_offers": [f"Oferta {index}" for index in range(21)]},
        headers=_auth(token),
    )

    assert too_long.status_code == 422
    assert too_many.status_code == 422


def test_operator_cannot_update_profile(client: TestClient) -> None:
    owner_token = _signup(client, email="owner@example.com", company="Loja A")
    operator_token = _operator_token(client, owner_token)

    read = client.get("/api/v1/companies/me/profile", headers=_auth(operator_token))
    write = client.put(
        "/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(operator_token)
    )

    assert read.status_code == 200
    assert write.status_code == 403


def test_profile_is_tenant_isolated(client: TestClient) -> None:
    token_a = _signup(client, email="a@example.com", company="Loja A")
    token_b = _signup(client, email="b@example.com", company="Loja B")
    client.put("/api/v1/companies/me/profile", json=FULL_PROFILE, headers=_auth(token_a))

    profile_b = client.get("/api/v1/companies/me/profile", headers=_auth(token_b)).json()

    assert profile_b["public_name"] is None
    assert profile_b["company_id"] != client.get(
        "/api/v1/companies/me/profile", headers=_auth(token_a)
    ).json()["company_id"]


def _profile(**values) -> SimpleNamespace:
    empty = {
        field: [] if field in company_profile.PROFILE_LIST_FIELDS else None
        for field in company_profile.PROFILE_FIELDS
    }
    return SimpleNamespace(**{**empty, **values})


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("field", "value", "weight"),
    [
        ("public_name", "Loja", 15),
        ("segment", "barbearia", 10),
        ("short_description", "Descrição", 15),
        ("main_offers", ["Corte"], 15),
        ("address", "Rua A", 10),
        ("service_hours", "9h às 18h", 15),
        ("payment_methods", ["PIX"], 10),
        ("official_contacts", ["WhatsApp"], 5),
        ("differentiators", ["Rápido"], 5),
        ("not_served", ["Domicílio"], 0),
        ("reference_point", "Praça", 0),
        ("holidays", "Fechado", 0),
        ("parking_or_access", "Rua", 0),
    ],
)
def test_profile_completion_weights(field: str, value, weight: int) -> None:
    assert company_profile.profile_completion(_profile()) == 0
    assert company_profile.profile_completion(_profile(**{field: value})) == weight


@pytest.mark.no_db
def test_profile_completion_is_100_when_all_scored_fields_are_filled() -> None:
    assert company_profile.profile_completion(_profile(**FULL_PROFILE)) == 100


@pytest.mark.no_db
def test_render_profile_text_lists_only_filled_fields() -> None:
    rendered = company_profile.render_profile_text(
        _profile(
            public_name="Barbearia Vintage",
            payment_methods=["PIX", "Cartão"],
            address="Rua das Flores, 100",
        )
    )

    assert rendered.splitlines() == [
        "Nome: Barbearia Vintage",
        "Endereço: Rua das Flores, 100",
        "Formas de pagamento: PIX, Cartão",
    ]
    assert company_profile.render_profile_text(_profile()) == ""
