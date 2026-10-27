"""Testes unitários dos módulos internos do Scheduling Core."""

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from app.scheduling import confirmation, drafts, parser, policy, resolver, responses, slots
from app.scheduling.models import AppointmentDraftStatus
from app.scheduling.schemas import AvailableSlot
from app.scheduling.service import AppointmentConflictError


def _slot(
    *,
    professional_name: str,
    starts_at: datetime,
    professional_id: uuid.UUID | None = None,
) -> AvailableSlot:
    return AvailableSlot(
        professional_id=professional_id or uuid.uuid4(),
        professional_name=professional_name,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        timezone="America/Fortaleza",
        duration_minutes=45,
    )


def test_parser_extracts_core_fields_without_model_authority() -> None:
    normalized = parser.normalize("Quero corte masculino dia 30 às 15 horas")

    extraction = parser.extract_appointment_data(
        "Quero corte masculino dia 30 às 15 horas",
        normalized,
        date(2026, 7, 29),
    )

    assert extraction.normalized == "quero corte masculino dia 30 as 15 horas"
    assert extraction.target_date == date(2026, 7, 30)
    assert extraction.preferred_time == "15:00"
    assert extraction.looks_like_operation is True
    assert parser.is_confirmation("pode confirmar") is True
    assert parser.is_cancel("não quero mais") is True
    # O contrato recebe texto normalizado, como no código de produção.
    assert parser.is_light_touch(parser.normalize("Olá tudo bem")) is True


def test_policy_does_not_treat_business_hours_as_scheduling_operation() -> None:
    assert not policy.is_scheduling_info_only(
        "Tudo bem, quero saber o horário de funcionamento de vocês"
    )
    assert not policy.looks_like_scheduling_request(
        "Tudo bem, quero saber o horário de funcionamento de vocês"
    )
    assert policy.looks_like_scheduling_request("Quero um horário para corte amanhã")


def test_policy_treats_numeric_date_with_time_as_scheduling_operation() -> None:
    # Formato que o extractor opcional injeta no texto normalizado.
    assert policy.looks_like_scheduling_operation(
        parser.normalize("queria passar no fim do mes corte de cabelo 30/07/2026 15h tarde")
    )
    assert policy.looks_like_scheduling_operation(parser.normalize("Dá pra 30/10 às 9:30?"))
    assert not policy.looks_like_scheduling_operation(
        parser.normalize("Vocês abrem no feriado de 12/10?")
    )


def test_slots_filter_present_and_serialize_available_slots() -> None:
    ana_morning = _slot(
        professional_name="Ana",
        starts_at=datetime(2026, 7, 30, 8, 0, tzinfo=UTC),
    )
    rafael_afternoon = _slot(
        professional_name="Rafael",
        starts_at=datetime(2026, 7, 30, 16, 0, tzinfo=UTC),
    )
    slots_list = [ana_morning, rafael_afternoon]

    filtered = slots.filter_slots(
        slots_list,
        {"preferred_professional_name": parser.normalize("Rafael")},
    )
    offered = slots.presentable_slots(slots_list, {})
    serialized = slots.slot_to_data(rafael_afternoon)

    assert filtered == [rafael_afternoon]
    assert {slot.professional_name for slot in offered} == {"Ana", "Rafael"}
    assert serialized["professional_name"] == "Rafael"
    assert serialized["starts_at"] == rafael_afternoon.starts_at.isoformat()


def test_resolver_applies_service_and_offered_slot_selection() -> None:
    service_id = uuid.uuid4()
    rafael_slot = {
        "professional_id": str(uuid.uuid4()),
        "professional_name": "Rafael",
        "starts_at": datetime(2026, 7, 30, 15, 0, tzinfo=UTC).isoformat(),
        "ends_at": datetime(2026, 7, 30, 15, 45, tzinfo=UTC).isoformat(),
        "timezone": "America/Fortaleza",
        "duration_minutes": 45,
    }
    services = [
        (
            SimpleNamespace(id=service_id, name="Corte masculino"),
            SimpleNamespace(),
            SimpleNamespace(),
        )
    ]
    normalized = parser.normalize("Quero corte masculino com Rafael")
    extraction = parser.extract_appointment_data(
        "Quero corte masculino com Rafael",
        normalized,
        date(2026, 7, 29),
    )

    result = resolver.apply_extraction(
        {"offered_slots": [rafael_slot]},
        normalized=normalized,
        extraction=extraction,
        services=services,
    )

    assert result.service_matched is True
    assert result.professional_matched is True
    assert result.option_selected is True
    assert result.data["service_id"] == str(service_id)
    assert result.data["preferred_professional_name"] == "rafael"
    assert result.data["selected_slot"] == rafael_slot


def test_resolver_matches_service_by_generic_description_when_name_is_not_exact() -> None:
    selected_id = uuid.uuid4()
    other_id = uuid.uuid4()
    services = [
        (
            SimpleNamespace(id=selected_id, name="Plano essencial"),
            SimpleNamespace(
                description="Atendimento inicial para diagnóstico financeiro.",
                category="Consultoria",
                notes="Indicado para primeira reunião.",
            ),
            SimpleNamespace(),
        ),
        (
            SimpleNamespace(id=other_id, name="Plano completo"),
            SimpleNamespace(
                description="Acompanhamento mensal com reuniões e relatórios.",
                category="Consultoria",
                notes="Indicado para empresas em operação.",
            ),
            SimpleNamespace(),
        ),
    ]
    normalized = parser.normalize("Quero o atendimento inicial")
    extraction = parser.extract_appointment_data(
        "Quero o atendimento inicial",
        normalized,
        date(2026, 7, 29),
    )

    result = resolver.apply_extraction(
        {},
        normalized=normalized,
        extraction=extraction,
        services=services,
    )

    assert result.service_matched is True
    assert result.data["service_id"] == str(selected_id)
    assert result.data["service_name"] == "Plano essencial"


def test_resolver_does_not_guess_service_when_natural_text_is_ambiguous() -> None:
    first_id = uuid.uuid4()
    second_id = uuid.uuid4()
    services = [
        (
            SimpleNamespace(id=first_id, name="Plano inicial"),
            SimpleNamespace(description="Atendimento inicial.", category=None, notes=None),
            SimpleNamespace(),
        ),
        (
            SimpleNamespace(id=second_id, name="Consulta inicial"),
            SimpleNamespace(description="Primeiro atendimento.", category=None, notes=None),
            SimpleNamespace(),
        ),
    ]
    normalized = parser.normalize("Quero atendimento inicial")
    extraction = parser.extract_appointment_data(
        "Quero atendimento inicial",
        normalized,
        date(2026, 7, 29),
    )

    result = resolver.apply_extraction(
        {},
        normalized=normalized,
        extraction=extraction,
        services=services,
    )

    assert result.service_matched is False
    assert result.service_mentioned is True
    assert "service_id" not in result.data
    assert [item["service_name"] for item in result.data["service_candidates"]] == [
        "Plano inicial",
        "Consulta inicial",
    ]

    selected = resolver.apply_extraction(
        result.data,
        normalized=parser.normalize("1"),
        extraction=parser.extract_appointment_data("1", parser.normalize("1"), date(2026, 7, 29)),
        services=services,
    )

    assert selected.service_matched is True
    assert selected.data["service_id"] == str(first_id)
    assert selected.data["service_name"] == "Plano inicial"


def test_responses_format_scheduling_messages() -> None:
    selected = {
        "professional_name": "Ana",
        "starts_at": datetime(2026, 7, 30, 11, 0, tzinfo=UTC).isoformat(),
        "timezone": "America/Fortaleza",
    }

    assert "cancelei" in responses.cancelled_draft()
    service_question = responses.question_for_missing(["service"], [])
    assert "Qual serviço" in service_question
    assert "número, nome ou uma descrição" in service_question
    ambiguous_question = responses.question_for_missing(
        ["service"],
        [],
        {
            "service_candidates": [
                {"service_name": "Plano inicial"},
                {"service_name": "Consulta inicial"},
            ]
        },
    )
    assert "mais de uma opção parecida" in ambiguous_question
    assert "1. Plano inicial" in ambiguous_question
    assert "Corte masculino" in responses.confirmation(
        {"service_name": "Corte masculino", "selected_slot": selected}
    )
    assert "30/07/2026" in responses.format_datetime(
        datetime(2026, 7, 30, 15, 0, tzinfo=UTC),
        "UTC",
    )


def test_parser_treats_stop_scheduling_phrases_as_cancel() -> None:
    assert parser.is_cancel(parser.normalize("Quero cancelar o agendamento"))
    assert parser.is_cancel(
        parser.normalize("Não quero continuar com o agendamento")
    )


def test_drafts_save_and_mark_completed_update_common_state() -> None:
    commits = []
    db = SimpleNamespace(commit=lambda: commits.append("commit"))
    inbound_message = SimpleNamespace(id=uuid.uuid4())
    draft = SimpleNamespace(
        status=AppointmentDraftStatus.COLLECTING,
        collected_data={},
        last_message_id=None,
        completed_appointment_id=None,
    )
    appointment_id = uuid.uuid4()

    drafts.save(
        db,
        draft,
        inbound_message=inbound_message,
        status=AppointmentDraftStatus.AWAITING_SLOT,
        data={"service_id": "service"},
    )
    drafts.mark_completed(
        db,
        draft,
        inbound_message=inbound_message,
        appointment_id=appointment_id,
        data={"done": True},
    )

    assert commits == ["commit", "commit"]
    assert draft.status == AppointmentDraftStatus.COMPLETED
    assert draft.last_message_id == inbound_message.id
    assert draft.completed_appointment_id == appointment_id
    assert draft.collected_data == {"done": True}


def test_confirmation_creates_command_and_marks_draft_completed(monkeypatch) -> None:
    service_id = uuid.uuid4()
    professional_id = uuid.uuid4()
    message_id = uuid.uuid4()
    appointment_id = uuid.uuid4()
    starts_at = datetime(2026, 7, 30, 15, 0, tzinfo=UTC)
    commands = []
    completed = []

    def fake_create(_db, _company, command):
        commands.append(command)
        return SimpleNamespace(
            id=appointment_id,
            professional_name_snapshot="Ana",
            starts_at=starts_at,
            timezone="America/Fortaleza",
        )

    monkeypatch.setattr(confirmation, "create_confirmed_appointment", fake_create)
    monkeypatch.setattr(
        confirmation.draft_session,
        "mark_completed",
        lambda *_args, **kwargs: completed.append(kwargs),
    )

    result = confirmation.confirm_from_draft(
        SimpleNamespace(),
        SimpleNamespace(id=uuid.uuid4()),
        customer=SimpleNamespace(
            id=uuid.uuid4(),
            display_name="Ciro",
            external_username="ciro",
            external_customer_id="123",
        ),
        conversation=SimpleNamespace(id=uuid.uuid4()),
        inbound_message=SimpleNamespace(id=message_id),
        agent=SimpleNamespace(id=uuid.uuid4()),
        draft=SimpleNamespace(id=uuid.uuid4()),
        data={
            "service_id": str(service_id),
            "service_name": "Corte masculino",
            "selected_slot": {
                "professional_id": str(professional_id),
                "starts_at": starts_at.isoformat(),
                "timezone": "America/Fortaleza",
            },
        },
    )

    assert result.needs_human is False
    assert "Agendamento confirmado" in result.answer
    assert commands[0].service_id == service_id
    assert commands[0].professional_id == professional_id
    assert commands[0].customer_contact == "@ciro"
    assert commands[0].confirmation_message_id == message_id
    assert completed[0]["appointment_id"] == appointment_id


def test_confirmation_handles_conflict_and_reopens_slot_selection(monkeypatch) -> None:
    saved = []

    def fake_create(*_args, **_kwargs):
        raise AppointmentConflictError("ocupado")

    monkeypatch.setattr(confirmation, "create_confirmed_appointment", fake_create)
    monkeypatch.setattr(
        confirmation.draft_session,
        "save",
        lambda *_args, **kwargs: saved.append(kwargs),
    )

    result = confirmation.confirm_from_draft(
        SimpleNamespace(),
        SimpleNamespace(id=uuid.uuid4()),
        customer=SimpleNamespace(
            id=uuid.uuid4(),
            display_name="Ciro",
            external_username=None,
            external_customer_id="123",
        ),
        conversation=SimpleNamespace(id=uuid.uuid4()),
        inbound_message=SimpleNamespace(id=uuid.uuid4()),
        agent=SimpleNamespace(id=uuid.uuid4()),
        draft=SimpleNamespace(id=uuid.uuid4()),
        data={
            "service_id": str(uuid.uuid4()),
            "service_name": "Corte masculino",
            "selected_slot": {
                "professional_id": str(uuid.uuid4()),
                "starts_at": datetime(2026, 7, 30, 15, 0, tzinfo=UTC).isoformat(),
                "timezone": "America/Fortaleza",
            },
            "offered_slots": ["old"],
        },
    )

    assert "indisponível" in result.answer
    assert saved[0]["status"] == AppointmentDraftStatus.AWAITING_SLOT
    assert "selected_slot" not in saved[0]["data"]
    assert "offered_slots" not in saved[0]["data"]
    assert saved[0]["data"]["service_name"] == "Corte masculino"
