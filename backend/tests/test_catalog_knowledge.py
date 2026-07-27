"""Catálogo estruturado de Produtos e Serviços dentro das Knowledge Bases."""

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


def _create_base(client: TestClient, token: str, name: str = "Catálogo") -> dict:
    response = client.post(
        "/api/v1/knowledge/bases",
        json={"name": name},
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _product_payload(name: str = "Camiseta") -> dict:
    return {
        "name": name,
        "description": "Camiseta de algodão.",
        "category": "Vestuário",
        "price_mode": "fixed",
        "price_amount": "49.90",
        "currency": "brl",
        "availability": "available",
        "notes": "Consultar cores disponíveis.",
        "sku": "CAM-001",
        "unit": "unidade",
    }


def _service_payload(name: str = "Corte de cabelo") -> dict:
    return {
        "name": name,
        "description": "Corte masculino ou feminino.",
        "category": "Beleza",
        "price_mode": "starting_at",
        "price_amount": "35.00",
        "currency": "BRL",
        "availability": "on_request",
        "duration_minutes": 45,
        "requires_scheduling": True,
    }


def _create_product(client: TestClient, token: str, base_id: str, payload=None):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/products",
        json=payload or _product_payload(),
        headers=_auth(token),
    )


def _create_service(client: TestClient, token: str, base_id: str, payload=None):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/services",
        json=payload or _service_payload(),
        headers=_auth(token),
    )


def _base(client: TestClient, token: str, base_id: str) -> dict:
    return client.get(
        f"/api/v1/knowledge/bases/{base_id}", headers=_auth(token)
    ).json()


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


def test_owner_manages_fixed_price_product(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    created = _create_product(client, token, knowledge_base["id"])
    assert created.status_code == 201
    product = created.json()
    assert product["price_amount"] == "49.90"
    assert product["currency"] == "BRL"
    assert product["sku"] == "CAM-001"
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2

    fetched = client.get(
        f"/api/v1/knowledge/products/{product['id']}", headers=_auth(token)
    )
    assert fetched.status_code == 200
    updated = client.patch(
        f"/api/v1/knowledge/products/{product['id']}",
        json={"price_amount": "54.90", "availability": "unavailable"},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["price_amount"] == "54.90"
    assert updated.json()["availability"] == "unavailable"
    assert _base(client, token, knowledge_base["id"])["content_version"] == 3


def test_owner_manages_starting_price_service(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    created = _create_service(client, token, knowledge_base["id"])
    assert created.status_code == 201
    service = created.json()
    assert service["price_mode"] == "starting_at"
    assert service["duration_minutes"] == 45
    assert service["requires_scheduling"] is True

    updated = client.patch(
        f"/api/v1/knowledge/services/{service['id']}",
        json={"duration_minutes": 60, "requires_scheduling": False},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["duration_minutes"] == 60
    assert updated.json()["requires_scheduling"] is False


def test_price_modes_enforce_consistent_amount(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)

    fixed_without_amount = _product_payload("Sem preço")
    fixed_without_amount["price_amount"] = None
    assert _create_product(
        client, token, knowledge_base["id"], fixed_without_amount
    ).status_code == 422

    on_request_with_amount = _product_payload("Consulta inválida")
    on_request_with_amount["price_mode"] = "on_request"
    assert _create_product(
        client, token, knowledge_base["id"], on_request_with_amount
    ).status_code == 422

    valid_on_request = _product_payload("Orçamento especial")
    valid_on_request["price_mode"] = "on_request"
    valid_on_request["price_amount"] = None
    created = _create_product(
        client, token, knowledge_base["id"], valid_on_request
    )
    assert created.status_code == 201
    assert created.json()["price_amount"] is None

    invalid_transition = client.patch(
        f"/api/v1/knowledge/products/{created.json()['id']}",
        json={"price_mode": "fixed"},
        headers=_auth(token),
    )
    assert invalid_transition.status_code == 400
    valid_transition = client.patch(
        f"/api/v1/knowledge/products/{created.json()['id']}",
        json={"price_mode": "fixed", "price_amount": "99.00"},
        headers=_auth(token),
    )
    assert valid_transition.status_code == 200


def test_names_are_unique_per_type_and_base_ignoring_case(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    first_base = _create_base(client, token, "Principal")
    second_base = _create_base(client, token, "Secundária")
    assert _create_product(client, token, first_base["id"]).status_code == 201

    duplicate = _product_payload("camiseta")
    assert _create_product(
        client, token, first_base["id"], duplicate
    ).status_code == 409
    same_name_service = _service_payload("Camiseta")
    assert _create_service(
        client, token, first_base["id"], same_name_service
    ).status_code == 201
    assert _create_product(
        client, token, second_base["id"]
    ).status_code == 201


def test_product_and_service_lists_remain_separate(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    _create_product(client, token, knowledge_base["id"])
    _create_service(client, token, knowledge_base["id"])

    products = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/products",
        headers=_auth(token),
    ).json()
    services = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/services",
        headers=_auth(token),
    ).json()
    assert len(products) == len(services) == 1
    assert "sku" in products[0] and "duration_minutes" not in products[0]
    assert "duration_minutes" in services[0] and "sku" not in services[0]


def test_catalog_archiving_and_idempotent_updates(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    product = _create_product(client, token, knowledge_base["id"]).json()
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2

    unchanged = client.patch(
        f"/api/v1/knowledge/products/{product['id']}",
        json={"name": product["name"], "price_amount": product["price_amount"]},
        headers=_auth(token),
    )
    assert unchanged.status_code == 200
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2

    archived = client.patch(
        f"/api/v1/knowledge/products/{product['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200
    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/products",
        headers=_auth(token),
    ).json() == []
    including_archived = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/products?include_archived=true",
        headers=_auth(token),
    ).json()
    assert including_archived[0]["status"] == "archived"


def test_operator_can_read_but_cannot_mutate_catalog(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    knowledge_base = _create_base(client, owner_token)
    product = _create_product(client, owner_token, knowledge_base["id"]).json()
    operator_token = _invite_operator(client, owner_token)

    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/products",
        headers=_auth(operator_token),
    ).status_code == 200
    assert _create_service(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert client.patch(
        f"/api/v1/knowledge/products/{product['id']}",
        json={"availability": "unavailable"},
        headers=_auth(operator_token),
    ).status_code == 403


def test_catalog_is_isolated_between_companies(client: TestClient) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    signup_b = _signup(client, "b@example.com", "Loja B")
    token_a = signup_a["access_token"]
    token_b = signup_b["access_token"]
    base_a = _create_base(client, token_a)
    product_a = _create_product(client, token_a, base_a["id"]).json()

    assert client.get(
        f"/api/v1/knowledge/products/{product_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert client.get(
        f"/api/v1/knowledge/bases/{base_a['id']}/products", headers=_auth(token_b)
    ).status_code == 404
    assert _create_service(client, token_b, base_a["id"]).status_code == 404


def test_archived_base_rejects_catalog_mutations(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    product = _create_product(client, token, knowledge_base["id"]).json()
    assert client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    ).status_code == 200

    assert _create_service(client, token, knowledge_base["id"]).status_code == 409
    assert client.patch(
        f"/api/v1/knowledge/products/{product['id']}",
        json={"availability": "unavailable"},
        headers=_auth(token),
    ).status_code == 409
