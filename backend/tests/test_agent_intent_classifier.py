"""Classificador de intenção do Agent Runtime."""

import pytest

from app.agent_runtime import intent_classifier
from app.agent_runtime.intent_classifier import classify_intent, classify_intent_decision
from app.agent_runtime.intent_embeddings import (
    IntentEmbeddingMatch,
    clear_intent_embedding_cache,
)
from app.agent_runtime.intents import AgentIntent, detect_intent
from app.ai.provider import AICompletion, AICompletionUsage
from app.core.config import get_settings

pytestmark = pytest.mark.no_db


class FakeIntentProvider:
    def __init__(self, content: str) -> None:
        self.content = content
        self.prompts: list[str] = []

    def complete(self, context: str) -> AICompletion:
        self.prompts.append(context)
        return AICompletion(
            content=self.content,
            provider="fake",
            model="fake-intent",
            usage=AICompletionUsage(input_tokens=5, output_tokens=5, total_tokens=10),
        )


class FakeEmbeddingProvider:
    def __init__(self, query_vector: list[float]) -> None:
        self.query_vector = query_vector
        self.calls: list[str | list[str]] = []

    def embed(self, inputs: str | list[str]) -> list[list[float]]:
        self.calls.append(inputs)
        if isinstance(inputs, str):
            return [self.query_vector]
        return [self._example_vector(text) for text in inputs]

    def _example_vector(self, text: str) -> list[float]:
        normalized = text.lower()
        if any(
            term in normalized
            for term in (
                "trabalham com agendamento",
                "ordem de chegada",
                "precisa marcar",
                "hora marcada",
                "como funciona",
            )
        ):
            return [1.0, 0.0, 0.0]
        if any(
            term in normalized
            for term in (
                "marcar um horário",
                "agendar para mim",
                "reservar amanhã",
                "agendar um corte",
                "fazer um agendamento",
            )
        ):
            return [0.0, 1.0, 0.0]
        if any(term in normalized for term in ("endereço", "serviços", "preço", "pix")):
            return [0.0, 0.0, 1.0]
        if any(term in normalized for term in ("tem horário", "agenda", "vaga amanhã")):
            return [0.7, 0.7, 0.0]
        return [0.0, 0.0, 1.0]


@pytest.fixture(autouse=True)
def reset_intent_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", False)
    monkeypatch.setattr(settings, "intent_embeddings_enabled", False)
    clear_intent_embedding_cache()
    yield
    clear_intent_embedding_cache()


def test_detect_intent_separates_info_question_from_create_request() -> None:
    assert (
        detect_intent("Vocês trabalham com agendamento? Ou é por ordem de chegada?")
        == AgentIntent.APPOINTMENT_INFO_QUESTION
    )
    assert (
        detect_intent("Consegue fazer agendamento para mim?")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert (
        detect_intent("Valentino eu queria fazer um outro agendamento para o dia 30")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert (
        detect_intent("Entendi, então eu quero fazer um agendamento")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert (
        detect_intent("Gostaria de realizar um agendamento")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert detect_intent("Ta certo") == AgentIntent.ACKNOWLEDGEMENT
    assert detect_intent("Legal") == AgentIntent.ACKNOWLEDGEMENT
    assert detect_intent("Não precisa..") == AgentIntent.ACKNOWLEDGEMENT
    assert detect_intent("Tá bem, obrigado!") == AgentIntent.THANKS
    assert detect_intent("Não entendi") == AgentIntent.CLARIFICATION_REQUEST
    assert (
        detect_intent("Deu certo meu agendamento pro dia 30?")
        == AgentIntent.APPOINTMENT_STATUS_QUESTION
    )
    assert (
        detect_intent("Queria saber quais agendamentos eu tenho?")
        == AgentIntent.APPOINTMENT_STATUS_QUESTION
    )
    assert (
        detect_intent("Quais os que eu tenho já agendado?")
        == AgentIntent.APPOINTMENT_STATUS_QUESTION
    )
    assert (
        detect_intent("Quero saber o horário de funcionamento de vocês")
        == AgentIntent.BUSINESS_INFO_QUESTION
    )
    assert (
        detect_intent("Você é uma agente virtual?")
        == AgentIntent.AGENT_IDENTITY_QUESTION
    )
    assert (
        detect_intent("Valentino você é ser humano ou uma ia?")
        == AgentIntent.AGENT_IDENTITY_QUESTION
    )
    assert (
        detect_intent("Quero falar com um atendente")
        == AgentIntent.HUMAN_REQUEST
    )


def test_low_risk_social_intents_do_not_hide_operational_message() -> None:
    assert (
        detect_intent("Obrigado, mas ainda quero cancelar meu horário")
        == AgentIntent.APPOINTMENT_STATUS_QUESTION
    )
    assert (
        detect_intent("Oi, queria fazer um agendamento")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert (
        detect_intent("Legal, posso marcar para amanhã?")
        == AgentIntent.APPOINTMENT_CREATE_REQUEST
    )
    assert (
        detect_intent("Tá certo, quero falar com atendente")
        == AgentIntent.HUMAN_REQUEST
    )


def test_classifier_only_locks_low_risk_intent_when_message_is_pure() -> None:
    pure = classify_intent_decision("Obrigado")
    mixed = classify_intent_decision("Obrigado, mas ainda quero cancelar meu horário")

    assert pure.intent == AgentIntent.THANKS
    assert pure.source == "deterministic_locked"
    assert mixed.intent == AgentIntent.APPOINTMENT_STATUS_QUESTION
    assert mixed.source == "deterministic_strong"


def test_classifier_disabled_uses_deterministic_router(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", False)

    assert classify_intent("Quero agendar amanhã") == AgentIntent.APPOINTMENT_CREATE_REQUEST


def test_classifier_uses_embedding_match_before_llm(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", True)
    monkeypatch.setattr(settings, "intent_embeddings_min_similarity", 0.70)
    monkeypatch.setattr(settings, "intent_embeddings_margin", 0.05)
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    llm_provider = FakeIntentProvider('{"intent":"appointment_create_request","confidence":0.99}')
    monkeypatch.setattr(
        intent_classifier,
        "rank_intents_by_embedding",
        lambda _message, settings: [
            IntentEmbeddingMatch(
                intent=AgentIntent.APPOINTMENT_INFO_QUESTION,
                similarity=0.97,
                margin=0.30,
            )
        ],
    )
    monkeypatch.setattr(intent_classifier, "build_intent_provider", lambda _settings: llm_provider)

    assert (
        classify_intent("Vocês funcionam com reserva prévia?")
        == AgentIntent.APPOINTMENT_INFO_QUESTION
    )
    assert not llm_provider.prompts


def test_classifier_skips_llm_when_deterministic_is_already_safe(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    provider = FakeIntentProvider('{"intent":"general","confidence":0.99}')
    monkeypatch.setattr(intent_classifier, "build_intent_provider", lambda _settings: provider)

    decision = classify_intent_decision("Quero agendar amanhã")

    assert decision.intent == AgentIntent.APPOINTMENT_CREATE_REQUEST
    assert decision.source == "deterministic_strong"
    assert provider.prompts == []


def test_classifier_decision_exposes_ranked_candidates(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", True)
    monkeypatch.setattr(settings, "intent_decision_min_score", 0.70)
    monkeypatch.setattr(settings, "intent_decision_margin", 0.04)
    monkeypatch.setattr(
        intent_classifier,
        "rank_intents_by_embedding",
        lambda _message, settings: [
            IntentEmbeddingMatch(
                intent=AgentIntent.APPOINTMENT_CREATE_REQUEST,
                similarity=0.93,
                margin=0.22,
            )
        ],
    )

    decision = classify_intent_decision("Dá para reservar uma reunião?")

    assert decision.intent == AgentIntent.APPOINTMENT_CREATE_REQUEST
    assert decision.source == "embedding"
    assert decision.score == pytest.approx(0.837)
    assert decision.candidates[0].raw_score == 0.93
    assert decision.candidates[0].intent == AgentIntent.APPOINTMENT_CREATE_REQUEST


def test_uncertain_appointment_ambiguous_requires_clarification(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", False)
    monkeypatch.setattr(settings, "intent_embeddings_enabled", False)

    decision = classify_intent_decision("agenda")

    assert decision.intent == AgentIntent.CLARIFICATION_REQUIRED
    assert decision.source == "policy_fallback_uncertain"


def test_strong_ambiguous_embedding_still_requires_clarification(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", True)
    monkeypatch.setattr(settings, "intent_embeddings_min_similarity", 0.70)
    monkeypatch.setattr(
        intent_classifier,
        "rank_intents_by_embedding",
        lambda _message, settings: [
            IntentEmbeddingMatch(
                intent=AgentIntent.APPOINTMENT_AMBIGUOUS,
                similarity=0.98,
                margin=0.80,
            )
        ],
    )

    decision = classify_intent_decision("Tem horário?")

    assert decision.intent == AgentIntent.CLARIFICATION_REQUIRED
    assert decision.candidates[0].intent == AgentIntent.APPOINTMENT_AMBIGUOUS
    assert decision.candidates[0].score == pytest.approx(0.882)


def test_embedding_classifier_can_classify_semantic_examples(monkeypatch) -> None:
    from app.agent_runtime.intent_embeddings import classify_intent_by_embedding

    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", True)
    monkeypatch.setattr(settings, "intent_embeddings_min_similarity", 0.70)
    monkeypatch.setattr(settings, "intent_embeddings_margin", 0.05)

    match = classify_intent_by_embedding(
        "Queria saber se funciona por ordem de chegada",
        settings=settings,
        provider=FakeEmbeddingProvider([1.0, 0.0, 0.0]),
    )

    assert match is not None
    assert match.intent == AgentIntent.APPOINTMENT_INFO_QUESTION


def test_embedding_classifier_rejects_low_margin(monkeypatch) -> None:
    from app.agent_runtime.intent_embeddings import classify_intent_by_embedding

    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", True)
    monkeypatch.setattr(settings, "intent_embeddings_min_similarity", 0.70)
    monkeypatch.setattr(settings, "intent_embeddings_margin", 0.40)

    match = classify_intent_by_embedding(
        "agenda",
        settings=settings,
        provider=FakeEmbeddingProvider([0.7, 0.7, 0.0]),
    )

    assert match is None


def test_classifier_uses_llm_when_enabled(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    monkeypatch.setattr(settings, "intent_classifier_confidence_threshold", 0.70)
    provider = FakeIntentProvider(
        '{"intent":"appointment_info_question","confidence":0.92}'
    )
    monkeypatch.setattr(intent_classifier, "build_intent_provider", lambda _settings: provider)

    assert classify_intent("agenda") == AgentIntent.APPOINTMENT_INFO_QUESTION
    assert provider.prompts


def test_classifier_falls_back_on_low_confidence(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    monkeypatch.setattr(settings, "intent_classifier_confidence_threshold", 0.70)
    monkeypatch.setattr(
        intent_classifier,
        "build_intent_provider",
        lambda _settings: FakeIntentProvider(
            '{"intent":"appointment_create_request","confidence":0.20}'
        ),
    )

    assert classify_intent("agenda") == AgentIntent.CLARIFICATION_REQUIRED


def test_classifier_falls_back_on_invalid_payload(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    monkeypatch.setattr(
        intent_classifier,
        "build_intent_provider",
        lambda _settings: FakeIntentProvider("não é json"),
    )

    assert classify_intent("Quero agendar amanhã") == AgentIntent.APPOINTMENT_CREATE_REQUEST
