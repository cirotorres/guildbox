from datetime import date, datetime
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.ai.provider import AICompletion, AICompletionUsage
from app.scheduling.agent_v2 import (
    GuildBoxSchedulingAdapter,
    SchedulingAgentAction,
    SchedulingAgentInput,
    SchedulingAgentSessionState,
    start_or_continue,
)
from app.scheduling.agent_v2 import adapters as scheduling_v2_adapters
from app.scheduling.agent_v2.sessions import _memory_to_payload
from app.scheduling.agent_v2.types import SchedulingAgentMemory
from app.scheduling.models import AppointmentSource

pytestmark = pytest.mark.no_db


def test_scheduling_agent_v2_starts_collecting_with_services() -> None:
    result = start_or_continue(
        SchedulingAgentInput(
            user_message="Quero fazer um agendamento",
            business_name="Empresa Demo",
            available_services=[{"name": "Consulta"}, {"name": "Avaliação"}],
        )
    )

    assert result.turn.state == SchedulingAgentSessionState.COLLECTING
    assert result.turn.action == SchedulingAgentAction.ASK_USER
    assert "Consulta" in result.turn.answer
    assert "Avaliação" in result.turn.answer
    assert result.turn.should_return_control is False
    assert "Nunca confirme um agendamento" in result.system_prompt


def test_scheduling_agent_v2_starts_collecting_without_services() -> None:
    result = start_or_continue(
        SchedulingAgentInput(
            user_message="Preciso reservar um horário",
            business_name="Empresa Demo",
        )
    )

    assert result.turn.state == SchedulingAgentSessionState.COLLECTING
    assert result.turn.action == SchedulingAgentAction.ASK_USER
    assert "o que você deseja reservar" in result.turn.answer


def test_scheduling_agent_v2_cancel_returns_control() -> None:
    result = start_or_continue(
        SchedulingAgentInput(
            user_message="Não quero mais, pode cancelar",
            business_name="Empresa Demo",
            session_state=SchedulingAgentSessionState.OFFERING_SLOTS,
        )
    )

    assert result.turn.state == SchedulingAgentSessionState.CANCELLED
    assert result.turn.action == SchedulingAgentAction.RETURN_TO_PRIMARY_AGENT
    assert result.turn.should_return_control is True
    assert "scheduling_v2_session_cancelled" in result.turn.warnings


def test_scheduling_agent_v2_uses_valid_model_decision() -> None:
    provider = FakeSchedulingProvider(
        """{
          "answer": "Claro. Qual data você prefere?",
          "state": "collecting",
          "action": "ask_user",
          "needs_human": false,
          "should_return_control": false,
          "warnings": ["model_decision"],
          "payload": {"missing": ["date"]}
        }"""
    )

    result = start_or_continue(
        SchedulingAgentInput(
            user_message="Quero reservar uma consulta",
            business_name="Empresa Demo",
            available_services=[{"name": "Consulta"}],
        ),
        provider=provider,
    )

    assert result.turn.answer == "Claro. Qual data você prefere?"
    assert result.turn.state == SchedulingAgentSessionState.COLLECTING
    assert result.turn.action == SchedulingAgentAction.ASK_USER
    assert result.turn.payload == {"missing": ["date"]}
    assert "Consulta" in provider.prompts[0]


def test_scheduling_agent_v2_falls_back_when_model_returns_invalid_json() -> None:
    result = start_or_continue(
        SchedulingAgentInput(
            user_message="Quero fazer um agendamento",
            business_name="Empresa Demo",
            available_services=[{"name": "Consulta"}],
        ),
        provider=FakeSchedulingProvider("isso não é json"),
    )

    assert result.turn.state == SchedulingAgentSessionState.COLLECTING
    assert "Consulta" in result.turn.answer
    assert result.turn.warnings == ["scheduling_v2_model_fallback"]


def test_scheduling_agent_v2_memory_payload_is_serializable() -> None:
    payload = _memory_to_payload(
        SchedulingAgentMemory(
            service_name="Consulta",
            preferred_period="tarde",
            professional_name="Ana",
        )
    )

    assert payload["service_name"] == "Consulta"
    assert payload["preferred_period"] == "tarde"
    assert payload["professional_name"] == "Ana"
    assert payload["updated_at"]


def test_guildbox_adapter_maps_reservable_items(monkeypatch) -> None:
    service_id = uuid4()

    def fake_services(_db, _company):
        return [
            SimpleNamespace(
                id=service_id,
                name="Consulta",
                description="Atendimento inicial",
                duration_minutes=45,
                price_mode="fixed",
                price_amount=None,
                currency="BRL",
            )
        ]

    monkeypatch.setattr(scheduling_v2_adapters.service, "list_schedulable_services", fake_services)
    adapter = _adapter()

    items = adapter.list_reservable_items()

    assert len(items) == 1
    assert items[0].id == service_id
    assert items[0].name == "Consulta"
    assert items[0].duration_minutes == 45


def test_guildbox_adapter_maps_slots(monkeypatch) -> None:
    service_id = uuid4()
    professional_id = uuid4()
    starts_at = datetime(2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza"))
    ends_at = datetime(2026, 8, 10, 15, 45, tzinfo=ZoneInfo("America/Fortaleza"))

    def fake_slots(_db, _company, received_service_id, target_date, **kwargs):
        assert received_service_id == service_id
        assert target_date == date(2026, 8, 10)
        assert kwargs["limit"] == 5
        return [
            SimpleNamespace(
                professional_id=professional_id,
                professional_name="Ana",
                starts_at=starts_at,
                ends_at=ends_at,
                timezone="America/Fortaleza",
                duration_minutes=45,
            )
        ]

    monkeypatch.setattr(scheduling_v2_adapters.service, "list_available_slots", fake_slots)
    adapter = _adapter()

    slots = adapter.list_slots(service_id, date(2026, 8, 10), limit=5)

    assert len(slots) == 1
    assert slots[0].professional_id == professional_id
    assert slots[0].professional_name == "Ana"
    assert slots[0].starts_at == starts_at


def test_guildbox_adapter_builds_agent_reservation_command(monkeypatch) -> None:
    service_id = uuid4()
    professional_id = uuid4()
    starts_at = datetime(2026, 8, 10, 15, 0, tzinfo=ZoneInfo("America/Fortaleza"))
    captured = {}

    def fake_create(_db, _company, command):
        captured["command"] = command
        return SimpleNamespace(id=uuid4())

    monkeypatch.setattr(
        scheduling_v2_adapters.service,
        "create_confirmed_appointment",
        fake_create,
    )
    adapter = _adapter()
    request = adapter.reservation_request(
        service_id=service_id,
        professional_id=professional_id,
        starts_at=starts_at,
        timezone="America/Fortaleza",
    )

    appointment = adapter.create_reservation(request)

    assert appointment.id
    command = captured["command"]
    assert command.service_id == service_id
    assert command.professional_id == professional_id
    assert command.source == AppointmentSource.AGENT
    assert command.customer_id == adapter.customer.id
    assert command.conversation_id == adapter.conversation.id
    assert command.created_by_agent_id == adapter.owner_agent.id
    assert command.confirmation_message_id == adapter.confirmation_message.id


def _adapter() -> GuildBoxSchedulingAdapter:
    company = SimpleNamespace(id=uuid4(), name="Empresa Demo")
    customer = SimpleNamespace(
        id=uuid4(),
        display_name="Ciro Torres",
        external_username="cirotorr",
        external_customer_id="1303925728438056",
    )
    agent = SimpleNamespace(id=uuid4(), name="Valentino")
    conversation = SimpleNamespace(id=uuid4(), agent_id=agent.id)
    message = SimpleNamespace(id=uuid4())
    return GuildBoxSchedulingAdapter(
        db=SimpleNamespace(),
        company=company,
        customer=customer,
        conversation=conversation,
        owner_agent=agent,
        confirmation_message=message,
    )


class FakeSchedulingProvider:
    def __init__(self, content: str) -> None:
        self.content = content
        self.prompts: list[str] = []

    def chat(self, messages, *, response_format=None, tools=None) -> AICompletion:
        self.prompts.append(messages[-1].content)
        return AICompletion(
            content=self.content,
            provider="fake",
            model="fake-scheduling",
            usage=AICompletionUsage(),
        )
