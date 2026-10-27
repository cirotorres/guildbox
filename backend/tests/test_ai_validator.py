"""Validação determinística da resposta, inclusive vazamento de instrução (0005 §4.8)."""

from types import SimpleNamespace

import pytest

from app.ai import validator

pytestmark = pytest.mark.no_db


def _agent(**overrides):
    values = {"never_promise": [], "forbidden_topics": []}
    values.update(overrides)
    return SimpleNamespace(**values)


def test_leak_check_replaces_answer_containing_never_promise() -> None:
    agent = _agent(never_promise=["desconto sem aprovação do gerente"])

    result = validator.validate_answer(
        "Claro! Posso dar DESCONTO SEM APROVACAO do gerente pra você.",
        has_evidence=True,
        max_characters=5_000,
        agent=agent,
    )

    assert result == validator.ValidatedAnswer(
        validator.HUMAN_OFFER_FALLBACK, False, "instruction_leak"
    )
    assert validator.leak_check("Resposta normal sobre horários.", agent) is False


def test_leak_check_covers_forbidden_topics() -> None:
    agent = _agent(forbidden_topics=["política partidária e eleições"])

    assert validator.leak_check(
        "Não falo de politica partidaria e eleicoes por aqui.", agent
    ) is True


def test_leak_check_ignores_short_items() -> None:
    agent = _agent(never_promise=["brinde", "frete"], forbidden_topics=["política"])

    result = validator.validate_answer(
        "Temos frete grátis acima de R$ 100 e não falamos de política.",
        has_evidence=True,
        max_characters=5_000,
        agent=agent,
    )

    assert result.warning is None
    assert result.answer.startswith("Temos frete grátis")
