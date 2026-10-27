"""Respostas fixas em módulo único (spec 0008 T4), sem mudar os textos."""

import typing
from types import SimpleNamespace

import pytest

from app.agent_runtime import replies
from app.agent_runtime.planner import PlannerDecision

pytestmark = pytest.mark.no_db


def test_replies_social_kinds_cover_all_values() -> None:
    annotation = PlannerDecision.model_fields["social_kind"].annotation
    kinds = {value for arg in typing.get_args(annotation) for value in typing.get_args(arg)}
    agent = SimpleNamespace(name="Bia")

    assert kinds == set(replies.SOCIAL_KINDS)
    for kind in kinds:
        assert replies.social_reply(kind, agent).strip()
    assert replies.social_reply("greeting", agent) == (
        "Olá! Tudo bem? Eu sou Bia. Como posso te ajudar hoje?"
    )
    assert replies.social_reply("thanks", agent) == (
        "Eu que agradeço! Se precisar de mais alguma coisa, estou por aqui."
    )


def test_fixed_texts_are_unchanged() -> None:
    assert replies.HUMAN_HANDOFF_MESSAGE == (
        "Certo, vou chamar um atendente humano para continuar com você."
    )
    assert replies.HUMAN_OFFER_DECLINED_MESSAGE == (
        "Tudo bem, não vou chamar um atendente humano agora. "
        "Se precisar de algo, continuo por aqui."
    )
    assert replies.CLARIFICATION_MESSAGE.startswith("Só para eu não entender errado")


def test_instant_responses_delegate_to_replies() -> None:
    from app.ai import instant_responses

    agent = SimpleNamespace(name="Bia")
    assert instant_responses.answer_if_instant(agent, "Bom dia") == replies.social_reply(
        "greeting", agent
    )
    assert instant_responses.answer_if_instant(agent, "Você é uma IA?") == (
        replies.social_reply("identity", agent)
    )
    assert instant_responses.answer_if_instant(agent, "Qual o endereço?") is None
