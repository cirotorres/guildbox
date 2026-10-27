from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.agent_runtime import scheduling as runtime_scheduling
from app.agent_runtime.capabilities import AgentTurnContext, AgentTurnKind
from app.agent_runtime.scheduling import AppointmentCapabilityV2
from app.scheduling.agent_v2.core import SchedulingAgentDecision
from app.scheduling.agent_v2.types import (
    SchedulingAgentAction,
    SchedulingAgentMemory,
    SchedulingAgentSessionState,
    SchedulingAgentTurn,
)

pytestmark = pytest.mark.no_db


def _stub_catalog(monkeypatch, rows_factory) -> None:
    """Serve as linhas antigas `(knowledge, catalog, details)` pelo `lookup` (spec 0006)."""
    from decimal import Decimal

    from app.knowledge.catalog_lookup import CatalogLookupItem

    def fake_lookup(*_args):
        items = []
        for knowledge, catalog, details in rows_factory():
            amount = getattr(catalog, "price_amount", None)
            items.append(
                CatalogLookupItem(
                    knowledge_id=knowledge.id,
                    knowledge_base_id=uuid4(),
                    kind="service",
                    name=knowledge.name,
                    description=getattr(catalog, "description", None),
                    category=None,
                    price_mode=str(getattr(catalog, "price_mode", "fixed")),
                    price_amount=None if amount is None else Decimal(str(amount)),
                    currency=getattr(catalog, "currency", "BRL"),
                    availability="available",
                    notes=None,
                    # A consulta antiga só devolvia serviços com duração.
                    duration_minutes=getattr(details, "duration_minutes", None) or 30,
                    requires_scheduling=True,
                    sku=None,
                    unit=None,
                    score=0.0,
                )
            )
        return items

    monkeypatch.setattr(runtime_scheduling.catalog_lookup, "lookup", fake_lookup)


def test_appointment_capability_v2_opens_session_and_answers(monkeypatch) -> None:
    opened = {}
    updated = {}

    def fake_get_active(_db, _company, _conversation):
        return None

    def fake_open(_db, _company, **kwargs):
        opened.update(kwargs)
        return SimpleNamespace(status=SchedulingAgentSessionState.COLLECTING.value)

    def fake_update(_db, session, **kwargs):
        updated["session"] = session
        updated.update(kwargs)
        return session

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        fake_get_active,
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "open_for_conversation",
        fake_open,
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        fake_update,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )

    context = _context(
        message="Quero fazer um agendamento",
        operation="create",
    )
    result = AppointmentCapabilityV2().handle(context)

    assert result is not None
    assert result.kind == AgentTurnKind.APPOINTMENT_RESPONSE
    assert "vou cuidar do seu agendamento" in result.answer
    assert opened["customer"] == context.customer
    assert opened["conversation"] == context.conversation
    assert opened["owner_agent"] == context.agent
    assert updated["state"] == SchedulingAgentSessionState.COLLECTING
    assert updated["last_message_id"] == context.inbound_message.id


def test_appointment_capability_v2_does_nothing_without_planner_decision(monkeypatch) -> None:
    from dataclasses import replace

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: (_ for _ in ()).throw(AssertionError("não consulta sessão")),
    )

    context = replace(_context(message="Qual o endereço de vocês?"), planner=None)

    assert AppointmentCapabilityV2().handle(context) is None


def test_appointment_capability_v2_executes_offer_slots_action(monkeypatch) -> None:
    service_id = uuid4()
    professional_id = uuid4()
    updated = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda _data: SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Vou consultar os horários.",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.OFFER_SLOTS,
                payload={
                    "service_id": str(service_id),
                    "target_date": "2026-08-10",
                },
            ),
            system_prompt="system",
            host_contract="host",
        ),
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.slots = [
        SimpleNamespace(
            professional_id=professional_id,
            professional_name="Ana",
            starts_at=datetime(
                2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
        )
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Pode ver horários?",
            operation="create",
        )
    )

    assert result is not None
    assert result.kind == AgentTurnKind.APPOINTMENT_RESPONSE
    assert "10/08 às 15:00 com Ana" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.OFFERING_SLOTS
    assert updated["memory"].offered_slots[0]["service_id"] == str(service_id)
    assert updated["memory"].offered_slots[0]["professional_name"] == "Ana"


def test_appointment_capability_v2_selects_offered_slot_without_model(
    monkeypatch,
) -> None:
    updated = {}
    slot = {
        "option": 1,
        "professional_id": str(uuid4()),
        "professional_name": "Ana",
        "service_name": "Corte clássico",
        "starts_at": "2026-08-10T15:00:00-03:00",
        "timezone": "America/Fortaleza",
    }

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.OFFERING_SLOTS.value,
            memory={"offered_slots": [slot]},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )

    def unexpected_model_call(_data):
        raise AssertionError("modelo não deve ser chamado para escolha direta de slot")

    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        unexpected_model_call,
    )

    result = AppointmentCapabilityV2().handle(
        _context(message="1", operation="create")
    )

    assert result is not None
    assert "Corte clássico" in result.answer
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert "sim, pode confirmar" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.AWAITING_CONFIRMATION
    assert updated["memory"].selected_slot == slot


def test_appointment_capability_v2_accepts_model_slot_selection(
    monkeypatch,
) -> None:
    updated = {}
    slot = {
        "option": 1,
        "professional_id": str(uuid4()),
        "professional_name": "Ana",
        "starts_at": "2026-08-10T15:00:00-03:00",
        "timezone": "America/Fortaleza",
    }

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.OFFERING_SLOTS.value,
            memory={"offered_slots": [slot]},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda _data: SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Vou separar esse horário.",
                state=SchedulingAgentSessionState.OFFERING_SLOTS,
                action=SchedulingAgentAction.SELECT_SLOT,
                payload={"option": 1},
            ),
            system_prompt="system",
            host_contract="host",
        ),
    )

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Pode ser esse mesmo",
            operation="create",
        )
    )

    assert result is not None
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.AWAITING_CONFIRMATION
    assert updated["memory"].selected_slot == slot


def test_appointment_capability_v2_selects_eighth_displayed_slot_by_professional_and_time(
    monkeypatch,
) -> None:
    updated = {}
    slots = []
    for index, (hour, professional) in enumerate(
        [
            ("13:00", "Ana"),
            ("13:00", "Rafael"),
            ("13:15", "Ana"),
            ("13:15", "Rafael"),
            ("13:30", "Ana"),
            ("13:30", "Rafael"),
            ("13:45", "Ana"),
            ("13:45", "Rafael"),
        ],
        start=1,
    ):
        slots.append(
            {
                "option": index,
                "service_id": str(uuid4()),
                "professional_id": str(uuid4()),
                "professional_name": professional,
                "starts_at": f"2026-08-05T{hour}:00-03:00",
                "timezone": "America/Fortaleza",
            }
        )

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.OFFERING_SLOTS.value,
            memory={"offered_slots": slots},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Tá bem, quero com o Rafael às 13:45",
            operation="create",
        )
    )

    assert result is not None
    assert "05/08/2026 às 13:45 com Rafael" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.AWAITING_CONFIRMATION
    assert updated["memory"].selected_slot == slots[7]


def test_appointment_capability_v2_confirms_selected_slot_and_creates_appointment(
    monkeypatch,
) -> None:
    service_id = uuid4()
    professional_id = uuid4()
    appointment_id = uuid4()
    closed = {}
    selected_slot = {
        "option": 1,
        "service_id": str(service_id),
        "service_name": "Corte clássico",
        "professional_id": str(professional_id),
        "professional_name": "Ana",
        "starts_at": "2026-08-10T15:00:00-03:00",
        "timezone": "America/Fortaleza",
    }

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.AWAITING_CONFIRMATION.value,
            memory={"selected_slot": selected_slot},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "close",
        lambda _db, session, **kwargs: closed.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )

    def unexpected_model_call(_data):
        raise AssertionError("modelo não deve ser chamado para confirmação direta")

    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        unexpected_model_call,
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.created_appointment_id = appointment_id
    FakeAdapter.created_requests = []

    context = _context(
        message="sim, pode confirmar",
        operation="create",
    )
    result = AppointmentCapabilityV2().handle(context)

    assert result is not None
    assert result.kind == AgentTurnKind.APPOINTMENT_RESPONSE
    assert "agendamento confirmado" in result.answer
    assert "Corte clássico" in result.answer
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert closed["state"] == SchedulingAgentSessionState.COMPLETED
    assert closed["completed_appointment_id"] == appointment_id
    assert FakeAdapter.created_requests[0].service_id == service_id
    assert FakeAdapter.created_requests[0].professional_id == professional_id
    assert FakeAdapter.created_requests[0].idempotency_key == context.inbound_message.id


def test_appointment_capability_v2_finds_confirmed_appointment_before_cancel(
    monkeypatch,
) -> None:
    appointment_id = uuid4()
    updated = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value,
            memory={},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.confirmed_appointments = [
        SimpleNamespace(
            id=appointment_id,
            starts_at=datetime(
                2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
            service_name="Corte clássico",
            professional_name="Ana",
        )
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Quero cancelar meu agendamento",
            operation="cancel",
        )
    )

    assert result is not None
    assert "Corte clássico" in result.answer
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert "sim, cancelar" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.AWAITING_CONFIRMATION
    assert updated["memory"].selected_appointment["id"] == str(appointment_id)


def test_appointment_capability_v2_lists_existing_appointments_status(
    monkeypatch,
) -> None:
    appointment_id = uuid4()
    closed = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value,
            memory={},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "close",
        lambda _db, session, **kwargs: closed.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.confirmed_appointments = [
        SimpleNamespace(
            id=appointment_id,
            starts_at=datetime(
                2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
            service_name="Corte clássico",
            professional_name="Ana",
        )
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Queria saber quais agendamentos eu tenho?",
            operation="status",
        )
    )

    assert result is not None
    assert result.needs_human is False
    assert "Encontrei este agendamento confirmado" in result.answer
    assert "Corte clássico" in result.answer
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert closed["state"] == SchedulingAgentSessionState.COMPLETED


def test_appointment_capability_v2_executes_model_list_appointments_action(
    monkeypatch,
) -> None:
    appointment_id = uuid4()
    closed = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value,
            memory={},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "close",
        lambda _db, session, **kwargs: closed.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda _data: SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Vou verificar seus agendamentos e retorno ao principal.",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.LIST_APPOINTMENTS,
            ),
            system_prompt="system",
            host_contract="host",
        ),
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.confirmed_appointments = [
        SimpleNamespace(
            id=appointment_id,
            starts_at=datetime(
                2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
            service_name="Corte clássico",
            professional_name="Ana",
        )
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Quais são?",
            operation="create",
        )
    )

    assert result is not None
    assert result.needs_human is False
    assert "Vou verificar" not in result.answer
    assert "Encontrei este agendamento confirmado" in result.answer
    assert "Corte clássico" in result.answer
    assert "10/08/2026 às 15:00 com Ana" in result.answer
    assert closed["state"] == SchedulingAgentSessionState.COMPLETED


def test_appointment_capability_v2_confirms_cancel_selected_appointment(
    monkeypatch,
) -> None:
    appointment_id = uuid4()
    closed = {}
    selected_appointment = {
        "option": 1,
        "id": str(appointment_id),
        "starts_at": "2026-08-10T15:00:00-03:00",
        "timezone": "America/Fortaleza",
        "service_name": "Corte clássico",
        "professional_name": "Ana",
    }

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.AWAITING_CONFIRMATION.value,
            memory={"selected_appointment": selected_appointment},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "close",
        lambda _db, session, **kwargs: closed.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [],
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.cancelled_appointment_ids = []

    result = AppointmentCapabilityV2().handle(
        _context(
            message="sim, cancelar",
            operation="cancel",
        )
    )

    assert result is not None
    assert "cancelei este agendamento" in result.answer
    assert "Corte clássico" in result.answer
    assert FakeAdapter.cancelled_appointment_ids == [appointment_id]
    assert closed["state"] == SchedulingAgentSessionState.COMPLETED
    assert closed["completed_appointment_id"] == appointment_id


def test_appointment_capability_v2_forces_offer_slots_when_memory_is_ready(
    monkeypatch,
) -> None:
    service_id = uuid4()
    morning_professional_id = uuid4()
    afternoon_professional_id = uuid4()
    updated = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value,
            memory={},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [
            (SimpleNamespace(id=service_id, name="Combo corte e barba"), None, None)
        ],
    )
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda _data: SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Qual data você prefere?",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.ASK_USER,
            ),
            system_prompt="system",
            host_contract="host",
        ),
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.slots = [
        SimpleNamespace(
            professional_id=morning_professional_id,
            professional_name="Ana",
            starts_at=datetime(
                2026, 8, 5, 8, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
        ),
        SimpleNamespace(
            professional_id=afternoon_professional_id,
            professional_name="Rafael",
            starts_at=datetime(
                2026, 8, 5, 15, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
        ),
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Quero o combo corte e barba para 05/08/2026 pela tarde",
            operation="create",
            service_text="combo corte e barba",
            date_text="05/08/2026",
            period="tarde",
        )
    )

    assert result is not None
    assert "05/08 às 15:00 com Rafael" in result.answer
    assert "05/08 às 08:00 com Ana" not in result.answer
    assert updated["state"] == SchedulingAgentSessionState.OFFERING_SLOTS
    assert updated["memory"].service_id == str(service_id)
    assert updated["memory"].service_name == "Combo corte e barba"
    assert updated["memory"].target_date.isoformat() == "2026-08-05"
    assert updated["memory"].preferred_period == "tarde"
    assert updated["memory"].offered_slots[0]["professional_name"] == "Rafael"


def test_appointment_capability_v2_offers_other_period_when_requested_period_has_no_slots(
    monkeypatch,
) -> None:
    service_id = uuid4()
    professional_id = uuid4()
    updated = {}

    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value,
            memory={},
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **kwargs: updated.update(kwargs) or session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [
            (SimpleNamespace(id=service_id, name="Consulta"), None, None)
        ],
    )
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda _data: SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Qual horário você prefere?",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.ASK_USER,
            ),
            system_prompt="system",
            host_contract="host",
        ),
    )
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.slots = [
        SimpleNamespace(
            professional_id=professional_id,
            professional_name="Ana",
            starts_at=datetime(
                2026, 8, 5, 8, 0, tzinfo=ZoneInfo("America/Fortaleza")
            ),
            timezone="America/Fortaleza",
        )
    ]

    result = AppointmentCapabilityV2().handle(
        _context(
            message="Quero Consulta dia 05 pela tarde",
            operation="create",
            service_text="Consulta",
            date_text="dia 05",
            period="tarde",
        )
    )

    assert result is not None
    assert "Não encontrei horários à tarde" in result.answer
    assert "05/08 às 08:00 com Ana" in result.answer
    assert updated["state"] == SchedulingAgentSessionState.OFFERING_SLOTS


def test_scheduling_v2_normalizes_relative_date_period_and_service() -> None:
    service_id = uuid4()

    from app.agent_runtime.planner import SchedulingSignal

    memory = runtime_scheduling._apply_planner_signal(
        SchedulingAgentMemory(),
        SchedulingSignal(
            operation="create", service_text="esse degradê", date_text="na quarta feira",
            period="pela tarde",
        ),
        [{"id": str(service_id), "name": "Degradê navalhado"}],
        current_date=datetime(2026, 8, 1).date(),
    )

    assert memory.service_id == str(service_id)
    assert memory.service_name == "Degradê navalhado"
    assert memory.target_date.isoformat() == "2026-08-05"
    assert memory.preferred_period == "tarde"


def _context(message: str, operation: str = "create", **signal) -> AgentTurnContext:
    """Contexto com a decisão `scheduling` do planner (a V2 só age com ela)."""
    from app.agent_runtime.planner import PlannerDecision

    agent = SimpleNamespace(
        id=uuid4(),
        name="Valentino",
        appointments_enabled=True,
        timezone="America/Fortaleza",
    )
    return AgentTurnContext(
        db=SimpleNamespace(),
        company=SimpleNamespace(id=uuid4(), name="Empresa Demo"),
        customer=SimpleNamespace(
            id=uuid4(),
            display_name="Ciro Torres",
            external_username="@ciro",
            external_customer_id="123",
        ),
        conversation=SimpleNamespace(
            id=uuid4(),
            channel_name_snapshot="Instagram",
        ),
        inbound_message=SimpleNamespace(id=uuid4(), content=message),
        agent=agent,
        history=[],
        planner=PlannerDecision.model_validate(
            {"route": "scheduling", "confidence": 1.0,
             "scheduling_signal": {"operation": operation, **signal}}
        ),
    )


class FakeAdapter:
    slots = []
    created_appointment_id = None
    created_requests = []
    confirmed_appointments = []
    cancelled_appointment_ids = []

    def __init__(self, *_args, **_kwargs) -> None:
        pass

    def list_slots(self, *_args, **_kwargs):
        return self.slots

    def reservation_request(self, **kwargs):
        return SimpleNamespace(**kwargs)

    def create_reservation(self, data):
        self.created_requests.append(data)
        return SimpleNamespace(id=self.created_appointment_id or uuid4())

    def list_customer_confirmed_appointments(self, **_kwargs):
        return self.confirmed_appointments

    def cancel_reservation(self, appointment_id, **_kwargs):
        self.cancelled_appointment_ids.append(appointment_id)
        return SimpleNamespace(id=appointment_id)



# --- Sinais do planner na V2 (spec 0008 §4, CA-8) ---------------------------


def _planner_context(message: str, signal: dict, *, enabled: bool = True) -> AgentTurnContext:
    from dataclasses import replace

    from app.agent_runtime.planner import PlannerDecision

    context = _context(message=message)
    context.agent.appointments_enabled = enabled
    decision = PlannerDecision.model_validate(
        {"route": "scheduling", "confidence": 0.9, "scheduling_signal": signal}
    )
    return replace(context, planner=decision)


def _ask_user_decision(captured: list):
    def specialist(data):
        captured.append(data)
        return SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Qual horário você prefere?",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.ASK_USER,
            ),
            system_prompt="system",
            host_contract="host",
        )

    return specialist


def test_disabled_appointments_with_create_signal_calls_human(monkeypatch) -> None:
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions, "get_active", lambda *_args: None
    )
    opened = []
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "open_for_conversation",
        lambda *_args, **_kwargs: opened.append(1),
    )

    result = AppointmentCapabilityV2().handle(
        _planner_context("bora deixar tudo certo pra sexta", {"operation": "create"},
                         enabled=False)
    )

    assert result is not None
    assert result.kind == AgentTurnKind.WAITING_HUMAN
    assert result.answer == runtime_scheduling.replies.APPOINTMENT_DISABLED_MESSAGE
    assert result.warnings == ["appointment_disabled"]
    assert opened == []


def test_info_operation_goes_to_knowledge(monkeypatch) -> None:
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions, "get_active", lambda *_args: None
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "open_for_conversation",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("não abre sessão")),
    )

    for enabled in (True, False):
        assert AppointmentCapabilityV2().handle(
            _planner_context("vocês trabalham com hora marcada?", {"operation": "info"},
                             enabled=enabled)
        ) is None


def test_signal_fills_memory_before_specialist(monkeypatch) -> None:
    service_id = uuid4()
    captured: list = []
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value, memory={}
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **_kwargs: session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [
            (SimpleNamespace(id=service_id, name="Corte de cabelo"), None, None),
            (SimpleNamespace(id=uuid4(), name="Barba completa"), None, None),
        ],
    )
    monkeypatch.setattr(runtime_scheduling, "start_or_continue_scheduling_v2",
                        _ask_user_decision(captured))
    monkeypatch.setattr(runtime_scheduling, "GuildBoxSchedulingAdapter", FakeAdapter)
    FakeAdapter.slots = []

    # A mensagem sozinha não diz serviço nem data: só o sinal do planner diz.
    AppointmentCapabilityV2().handle(
        _planner_context(
            "aquele de sempre, quando der",
            {"operation": "create", "service_text": "corte", "date_text": "amanhã",
             "period": "tarde", "time_text": "15h"},
        )
    )

    memory = captured[0].memory
    today = datetime.now(ZoneInfo("America/Fortaleza")).date()
    assert memory.service_id == str(service_id)
    assert memory.service_name == "Corte de cabelo"
    assert memory.target_date.toordinal() == today.toordinal() + 1
    assert memory.preferred_period == "tarde"
    assert memory.preferred_time == "15:00"


def test_detectors_skipped_when_planner_present(monkeypatch) -> None:
    captured: list = []
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "get_active",
        lambda *_args: SimpleNamespace(
            status=SchedulingAgentSessionState.COLLECTING.value, memory={}
        ),
    )
    monkeypatch.setattr(
        runtime_scheduling.scheduling_agent_sessions,
        "update_after_turn",
        lambda _db, session, **_kwargs: session,
    )
    _stub_catalog(
        monkeypatch,
        lambda *_args: [(SimpleNamespace(id=uuid4(), name="Corte clássico"), None, None)],
    )
    monkeypatch.setattr(runtime_scheduling, "start_or_continue_scheduling_v2",
                        _ask_user_decision(captured))
    for message in ("Quanto tá o corte masculino?", "Quais dias vocês atendem?"):
        result = AppointmentCapabilityV2().handle(
            _planner_context(message, {"operation": "create"})
        )
        assert result is not None
        assert result.answer == "Qual horário você prefere?"
    assert len(captured) == 2


@pytest.mark.parametrize(
    ("message", "period"),
    [
        ("Quero cortar o cabelo amanhã à tarde", "tarde"),
        ("amanhã de manhã", "manha"),
        ("pode ser amanhã?", None),
        ("depois de amanhã cedo", "manha"),
        ("amanhã à noite", "noite"),
    ],
)
def test_extract_period_does_not_read_manha_inside_amanha(message, period) -> None:
    assert runtime_scheduling._extract_period(message) == period
