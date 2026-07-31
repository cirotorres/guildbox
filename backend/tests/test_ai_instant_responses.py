"""Respostas sociais que não devem consumir provider de IA."""

import uuid
from datetime import datetime

import pytest

from app.agents.models import Agent, AgentStatus, OutsideHoursBehavior
from app.ai.instant_responses import answer_if_instant


def _agent() -> Agent:
    return Agent(
        id=uuid.uuid4(),
        company_id=uuid.uuid4(),
        channel_id=uuid.uuid4(),
        name="Valentino",
        avatar_id="icon-f-1",
        objective="Recepcionar clientes.",
        personality="Gentil.",
        communication_tone="Profissional",
        behavior_rules=[],
        timezone="America/Fortaleza",
        weekly_schedule={},
        outside_hours_behavior=OutsideHoursBehavior.IGNORE_MESSAGES,
        outside_hours_message=None,
        config_version=1,
        status=AgentStatus.ACTIVE,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )


@pytest.mark.parametrize(
    "message",
    [
        "Oi",
        "Oii!",
        "Olá",
        "Opa",
        "E aí",
        "eai",
        "iai tudo bem?",
        "Salve",
        "Bom dia!",
        "Olá tudo bem? Boa noite",
        "Boa noite, tudo bem?",
        "Boa tarde, tudo bem?",
        "Tudo bom?",
        "td bem?",
        "Como vai?",
    ],
)
def test_greetings_return_arrival_response(message: str) -> None:
    answer = answer_if_instant(_agent(), message)

    assert answer is not None
    assert "Como posso te ajudar" in answer


@pytest.mark.parametrize(
    "message",
    [
        "Obrigado!",
        "Obrigada",
        "Obrigadão",
        "obg",
        "brigado",
        "valeu",
        "vlw",
        "show obrigado",
    ],
)
def test_thanks_return_cordial_response(message: str) -> None:
    answer = answer_if_instant(_agent(), message)

    assert answer is not None
    assert "agradeço" in answer


@pytest.mark.parametrize(
    "message",
    [
        "Tchau",
        "xau",
        "Até logo",
        "até mais!",
        "Até depois",
        "Falou",
        "flw",
        "vou nessa",
        "Tenha uma boa noite",
    ],
)
def test_farewells_return_closing_response(message: str) -> None:
    answer = answer_if_instant(_agent(), message)

    assert answer is not None
    assert "Até mais" in answer


@pytest.mark.parametrize(
    "message",
    [
        "Oi, quero agendar corte amanhã",
        "Obrigado, quero marcar outro horário",
        "Tchau, mas antes quero falar com atendente",
    ],
)
def test_longer_operational_messages_do_not_match(message: str) -> None:
    assert answer_if_instant(_agent(), message) is None
