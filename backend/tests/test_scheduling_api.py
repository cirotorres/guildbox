"""Contrato HTTP administrativo de agendamentos."""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.companies.models import Invitation


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(
    client: TestClient,
    email: str = "owner@example.com",
    company: str = "Empresa Agenda",
) -> str:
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


def _create_service(client: TestClient, token: str, name: str = "Corte") -> dict:
    knowledge_base = client.post(
        "/api/v1/knowledge/bases",
        json={"name": f"Serviços {name}"},
        headers=_auth(token),
    ).json()
    response = client.post(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/services",
        json={
            "name": name,
            "price_mode": "fixed",
            "price_amount": "45.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 45,
            "requires_scheduling": True,
        },
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _create_professional(
    client: TestClient, token: str, service_id: str, name: str = "Ana"
) -> dict:
    created = client.post(
        "/api/v1/scheduling/professionals",
        json={"name": name, "timezone": "America/Fortaleza"},
        headers=_auth(token),
    )
    assert created.status_code == 201
    professional = created.json()
    linked = client.put(
        f"/api/v1/scheduling/professionals/{professional['id']}/services",
        json={"services": [{"service_id": service_id}]},
        headers=_auth(token),
    )
    assert linked.status_code == 200
    scheduled = client.put(
        f"/api/v1/scheduling/professionals/{professional['id']}/availability",
        json={
            "rules": [
                {
                    "weekday": weekday,
                    "start_time": "08:00",
                    "end_time": "12:00",
                }
                for weekday in range(5)
            ]
        },
        headers=_auth(token),
    )
    assert scheduled.status_code == 200
    return scheduled.json()


def _next_weekday() -> date:
    target = datetime.now(UTC).date() + timedelta(days=1)
    while target.weekday() >= 5:
        target += timedelta(days=1)
    return target


def _first_slot(
    client: TestClient, token: str, service_id: str, professional_id: str
) -> dict:
    response = client.get(
        "/api/v1/scheduling/slots",
        params={
            "service_id": service_id,
            "professional_id": professional_id,
            "target_date": _next_weekday().isoformat(),
        },
        headers=_auth(token),
    )
    assert response.status_code == 200
    assert response.json()
    return response.json()[0]


def _invite_operator(client: TestClient, db_session, owner_token: str) -> str:
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": "operator@example.com"},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    invitation = db_session.scalar(
        select(Invitation).where(Invitation.email == "operator@example.com")
    )
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": invitation.token,
            "name": "Operador",
            "password": "operatorpass",
        },
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def test_owner_configures_professional_and_lists_slots(client: TestClient) -> None:
    token = _signup(client)
    service = _create_service(client, token)
    professional = _create_professional(client, token, service["id"])

    services = client.get(
        "/api/v1/scheduling/services", headers=_auth(token)
    ).json()
    professionals = client.get(
        "/api/v1/scheduling/professionals", headers=_auth(token)
    ).json()
    slot = _first_slot(client, token, service["id"], professional["id"])

    assert services[0]["name"] == "Corte"
    assert professionals[0]["services"][0]["service_id"] == service["id"]
    assert len(professionals[0]["availability_rules"]) == 5
    assert slot["duration_minutes"] == 45


def test_operator_operates_appointments_but_cannot_configure(
    client: TestClient, db_session
) -> None:
    owner_token = _signup(client)
    service = _create_service(client, owner_token)
    professional = _create_professional(client, owner_token, service["id"])
    operator_token = _invite_operator(client, db_session, owner_token)
    slot = _first_slot(
        client, operator_token, service["id"], professional["id"]
    )

    forbidden = client.post(
        "/api/v1/scheduling/professionals",
        json={"name": "Rafael"},
        headers=_auth(operator_token),
    )
    assert forbidden.status_code == 403

    created = client.post(
        "/api/v1/scheduling/appointments",
        json={
            "service_id": service["id"],
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "customer_name": "Cliente eventual",
            "customer_contact": "@cliente",
            "notes": "Primeira visita",
            "idempotency_key": "bfa64cc7-1943-44cb-97a1-d20499c7fc88",
        },
        headers=_auth(operator_token),
    )
    assert created.status_code == 201
    assert created.json()["items"][0]["service_name"] == "Corte"

    active_delete = client.delete(
        f"/api/v1/scheduling/appointments/{created.json()['id']}",
        headers=_auth(owner_token),
    )
    assert active_delete.status_code == 409

    repeated = client.post(
        "/api/v1/scheduling/appointments",
        json={
            "service_id": service["id"],
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "customer_name": "Cliente eventual",
            "idempotency_key": "bfa64cc7-1943-44cb-97a1-d20499c7fc88",
        },
        headers=_auth(operator_token),
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == created.json()["id"]

    cancelled = client.post(
        f"/api/v1/scheduling/appointments/{created.json()['id']}/cancel",
        json={"reason": "Cliente solicitou cancelamento"},
        headers=_auth(operator_token),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancelled_by_user_id"] is not None

    forbidden_delete = client.delete(
        f"/api/v1/scheduling/appointments/{created.json()['id']}",
        headers=_auth(operator_token),
    )
    assert forbidden_delete.status_code == 403

    deleted = client.delete(
        f"/api/v1/scheduling/appointments/{created.json()['id']}",
        headers=_auth(owner_token),
    )
    assert deleted.status_code == 204

    missing = client.get(
        f"/api/v1/scheduling/appointments/{created.json()['id']}",
        headers=_auth(owner_token),
    )
    assert missing.status_code == 404


def test_blocks_remove_slots_and_owner_can_remove_block(client: TestClient) -> None:
    token = _signup(client)
    service = _create_service(client, token)
    professional = _create_professional(client, token, service["id"])
    slot = _first_slot(client, token, service["id"], professional["id"])

    block = client.post(
        "/api/v1/scheduling/availability-blocks",
        json={
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "ends_at": slot["ends_at"],
            "reason": "Reunião interna",
        },
        headers=_auth(token),
    )
    assert block.status_code == 201
    slots = client.get(
        "/api/v1/scheduling/slots",
        params={
            "service_id": service["id"],
            "professional_id": professional["id"],
            "target_date": _next_weekday().isoformat(),
        },
        headers=_auth(token),
    ).json()
    assert slot["starts_at"] not in {item["starts_at"] for item in slots}

    removed = client.delete(
        f"/api/v1/scheduling/availability-blocks/{block.json()['id']}",
        headers=_auth(token),
    )
    assert removed.status_code == 204


def test_confirmed_appointment_blocks_same_professional_for_other_service(
    client: TestClient,
) -> None:
    token = _signup(client)
    haircut = _create_service(client, token, "Corte")
    beard = _create_service(client, token, "Barba")
    professional = _create_professional(client, token, haircut["id"])
    linked = client.put(
        f"/api/v1/scheduling/professionals/{professional['id']}/services",
        json={
            "services": [
                {"service_id": haircut["id"]},
                {"service_id": beard["id"]},
            ]
        },
        headers=_auth(token),
    )
    assert linked.status_code == 200

    slot = _first_slot(client, token, haircut["id"], professional["id"])
    created = client.post(
        "/api/v1/scheduling/appointments",
        json={
            "service_id": haircut["id"],
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "customer_name": "Cliente",
            # Obrigatório no contrato (API.md, criação manual, passo 4).
            "idempotency_key": "5d0c8f7e-2b1a-4c3d-9e8f-7a6b5c4d3e21",
        },
        headers=_auth(token),
    )
    assert created.status_code == 201

    beard_slots = client.get(
        "/api/v1/scheduling/slots",
        params={
            "service_id": beard["id"],
            "professional_id": professional["id"],
            "target_date": _next_weekday().isoformat(),
        },
        headers=_auth(token),
    )
    assert beard_slots.status_code == 200
    assert slot["starts_at"] not in {item["starts_at"] for item in beard_slots.json()}

    overlapping = client.post(
        "/api/v1/scheduling/appointments",
        json={
            "service_id": beard["id"],
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "customer_name": "Outro cliente",
            "idempotency_key": "9e2a4b6c-8d0f-4a1b-b3c5-d7e9f1a2b4c6",
        },
        headers=_auth(token),
    )
    assert overlapping.status_code == 409


def test_rejects_overlapping_availability_and_cross_tenant_links(
    client: TestClient,
) -> None:
    token = _signup(client)
    service = _create_service(client, token)
    professional = client.post(
        "/api/v1/scheduling/professionals",
        json={"name": "Ana"},
        headers=_auth(token),
    ).json()
    overlap = client.put(
        f"/api/v1/scheduling/professionals/{professional['id']}/availability",
        json={
            "rules": [
                {"weekday": 0, "start_time": "08:00", "end_time": "12:00"},
                {"weekday": 0, "start_time": "11:00", "end_time": "13:00"},
            ]
        },
        headers=_auth(token),
    )
    assert overlap.status_code == 400
    null_update = client.patch(
        f"/api/v1/scheduling/professionals/{professional['id']}",
        json={"active": None},
        headers=_auth(token),
    )
    assert null_update.status_code == 422

    other_token = _signup(client, "other@example.com", "Outra empresa")
    other_professional = client.post(
        "/api/v1/scheduling/professionals",
        json={"name": "Outro"},
        headers=_auth(other_token),
    ).json()
    cross_tenant = client.put(
        f"/api/v1/scheduling/professionals/{other_professional['id']}/services",
        json={"services": [{"service_id": service["id"]}]},
        headers=_auth(other_token),
    )
    assert cross_tenant.status_code == 404


def test_filters_and_hides_other_company_appointments(client: TestClient) -> None:
    token = _signup(client)
    service = _create_service(client, token)
    professional = _create_professional(client, token, service["id"])
    slot = _first_slot(client, token, service["id"], professional["id"])
    created = client.post(
        "/api/v1/scheduling/appointments",
        json={
            "service_id": service["id"],
            "professional_id": professional["id"],
            "starts_at": slot["starts_at"],
            "customer_name": "Cliente",
            "idempotency_key": "77b0e715-a9fa-4a37-a6db-5293c599185a",
        },
        headers=_auth(token),
    ).json()

    listed = client.get(
        "/api/v1/scheduling/appointments",
        params={
            "professional_id": professional["id"],
            "status": "confirmed",
        },
        headers=_auth(token),
    )
    assert [item["id"] for item in listed.json()] == [created["id"]]

    other_token = _signup(client, "other@example.com", "Outra empresa")
    hidden = client.get(
        f"/api/v1/scheduling/appointments/{created['id']}",
        headers=_auth(other_token),
    )
    assert hidden.status_code == 404
