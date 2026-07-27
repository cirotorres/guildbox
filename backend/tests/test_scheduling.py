"""Fundação de disponibilidade e reservas do módulo de agendamentos."""

import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.companies.models import Company, User
from app.core.exceptions import DomainError
from app.knowledge.models import Knowledge
from app.scheduling.models import (
    AppointmentItem,
    AvailabilityBlock,
    AvailabilityRule,
    Professional,
    ProfessionalService,
)
from app.scheduling.schemas import AppointmentCreateCommand
from app.scheduling.service import (
    AppointmentConflictError,
    create_confirmed_appointment,
    list_available_slots,
)


def _setup_catalog(client: TestClient, db_session, email: str = "owner@example.com"):
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Empresa Agenda",
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    ).json()
    headers = {"Authorization": f"Bearer {signup['access_token']}"}
    knowledge_base = client.post(
        "/api/v1/knowledge/bases",
        json={"name": "Serviços"},
        headers=headers,
    ).json()
    service = client.post(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/services",
        json={
            "name": "Corte",
            "price_mode": "fixed",
            "price_amount": "45.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 45,
            "requires_scheduling": True,
        },
        headers=headers,
    ).json()
    company = db_session.scalar(select(Company).join(User).where(User.email == email))
    user = db_session.scalar(select(User).where(User.email == email))
    professional = Professional(
        company_id=company.id,
        name="Ana",
        timezone="America/Fortaleza",
    )
    db_session.add(professional)
    db_session.flush()
    db_session.add(
        ProfessionalService(
            company_id=company.id,
            professional_id=professional.id,
            service_id=uuid.UUID(service["id"]),
        )
    )
    for weekday in range(5):
        db_session.add(
            AvailabilityRule(
                company_id=company.id,
                professional_id=professional.id,
                weekday=weekday,
                start_time=time(8),
                end_time=time(12),
            )
        )
    db_session.commit()
    return company, user, professional, uuid.UUID(service["id"])


def _next_weekday() -> date:
    target = datetime.now(UTC).date() + timedelta(days=1)
    while target.weekday() >= 5:
        target += timedelta(days=1)
    return target


def test_lists_available_slots_from_service_duration(client, db_session) -> None:
    company, _, professional, service_id = _setup_catalog(client, db_session)
    target = _next_weekday()
    slots = list_available_slots(
        db_session,
        company,
        service_id,
        target,
        now=datetime.combine(
            target - timedelta(days=1), time.min, tzinfo=UTC
        ),
    )

    assert slots
    assert slots[0].professional_id == professional.id
    assert slots[0].duration_minutes == 45
    assert slots[0].starts_at.hour == 8


def test_block_removes_overlapping_slots(client, db_session) -> None:
    company, _, professional, service_id = _setup_catalog(client, db_session)
    target = _next_weekday()
    starts_at = datetime.combine(
        target, time(8), tzinfo=professional_timezone()
    )
    db_session.add(
        AvailabilityBlock(
            company_id=company.id,
            professional_id=professional.id,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=1),
            reason="Reunião",
        )
    )
    db_session.commit()

    slots = list_available_slots(
        db_session,
        company,
        service_id,
        target,
        now=datetime.combine(
            target - timedelta(days=1), time.min, tzinfo=UTC
        ),
    )
    assert all(slot.starts_at.hour >= 9 for slot in slots)


def professional_timezone():
    from zoneinfo import ZoneInfo

    return ZoneInfo("America/Fortaleza")


def test_confirmed_appointment_is_idempotent_and_snapshotted(
    client, db_session
) -> None:
    company, user, professional, service_id = _setup_catalog(client, db_session)
    target = _next_weekday()
    starts_at = datetime.combine(target, time(9), tzinfo=professional_timezone())
    key = uuid.uuid4()
    command = AppointmentCreateCommand(
        service_id=service_id,
        professional_id=professional.id,
        starts_at=starts_at,
        timezone="America/Fortaleza",
        customer_name="Cliente eventual",
        created_by_user_id=user.id,
        source="manual",
        idempotency_key=key,
    )

    first = create_confirmed_appointment(db_session, company, command)
    second = create_confirmed_appointment(db_session, company, command)
    item = db_session.scalar(
        select(AppointmentItem).where(AppointmentItem.appointment_id == first.id)
    )

    assert second.id == first.id
    assert first.professional_name_snapshot == "Ana"
    assert item is not None
    assert item.service_name_snapshot == "Corte"
    assert str(item.unit_price) == "45.00"
    assert item.duration_minutes == 45


def test_rejects_overlap_and_cross_tenant_service(client, db_session) -> None:
    company, user, professional, service_id = _setup_catalog(client, db_session)
    target = _next_weekday()
    starts_at = datetime.combine(target, time(10), tzinfo=professional_timezone())
    command = AppointmentCreateCommand(
        service_id=service_id,
        professional_id=professional.id,
        starts_at=starts_at,
        timezone="America/Fortaleza",
        customer_name="Primeiro",
        created_by_user_id=user.id,
        source="manual",
    )
    create_confirmed_appointment(db_session, company, command)
    with pytest.raises(AppointmentConflictError):
        create_confirmed_appointment(
            db_session,
            company,
            command.model_copy(update={"customer_name": "Segundo"}),
        )

    other_company, other_user, other_professional, _ = _setup_catalog(
        client, db_session, "other@example.com"
    )
    with pytest.raises(DomainError):
        create_confirmed_appointment(
            db_session,
            other_company,
            AppointmentCreateCommand(
                service_id=service_id,
                professional_id=other_professional.id,
                starts_at=starts_at,
                timezone="America/Fortaleza",
                customer_name="Outro tenant",
                created_by_user_id=other_user.id,
                source="manual",
            ),
        )
    assert db_session.get(Knowledge, service_id).company_id == company.id


def test_agent_command_requires_conversation_and_customer_confirmation() -> None:
    with pytest.raises(ValidationError):
        AppointmentCreateCommand(
            service_id=uuid.uuid4(),
            professional_id=uuid.uuid4(),
            starts_at=datetime.now(UTC) + timedelta(days=1),
            timezone="America/Fortaleza",
            customer_name="Cliente",
            created_by_agent_id=uuid.uuid4(),
            source="agent",
        )
