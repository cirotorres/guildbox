"""Classificação opcional de intenção por modelo pequeno."""

import json
from dataclasses import dataclass

from app.agent_runtime.intent_embeddings import rank_intents_by_embedding
from app.agent_runtime.intents import AgentIntent, detect_intent
from app.ai.provider import AIProviderError, build_intent_provider
from app.core.config import get_settings

ALLOWED_INTENTS = ", ".join(intent.value for intent in AgentIntent)
DETERMINISTIC_STRONG_SCORE = 0.88
DETERMINISTIC_AMBIGUOUS_SCORE = 0.56
LOCKED_DETERMINISTIC_INTENTS = {
    AgentIntent.GREETING,
    AgentIntent.THANKS,
    AgentIntent.FAREWELL,
    AgentIntent.ACKNOWLEDGEMENT,
    AgentIntent.CLARIFICATION_REQUEST,
    AgentIntent.AGENT_IDENTITY_QUESTION,
    AgentIntent.BUSINESS_INFO_QUESTION,
    AgentIntent.HUMAN_REQUEST,
}


@dataclass(frozen=True)
class IntentCandidate:
    intent: AgentIntent
    score: float
    source: str
    margin: float | None = None


@dataclass(frozen=True)
class IntentDecision:
    intent: AgentIntent
    source: str
    score: float
    margin: float
    candidates: tuple[IntentCandidate, ...]
    deterministic_intent: AgentIntent


def classify_intent(message: str) -> AgentIntent:
    """Classifica intenção com camadas baratas antes do LLM opcional."""
    return classify_intent_decision(message).intent


def classify_intent_decision(message: str) -> IntentDecision:
    """Classifica intenção com candidatos pontuados e fallback auditável."""
    deterministic = detect_intent(message)
    if deterministic in LOCKED_DETERMINISTIC_INTENTS:
        return IntentDecision(
            intent=deterministic,
            source="deterministic_locked",
            score=1.0,
            margin=1.0,
            candidates=(
                IntentCandidate(
                    intent=deterministic,
                    score=1.0,
                    source="deterministic_locked",
                    margin=1.0,
                ),
            ),
            deterministic_intent=deterministic,
        )

    settings = get_settings()
    candidates: list[IntentCandidate] = []
    if deterministic != AgentIntent.GENERAL:
        candidates.append(
            IntentCandidate(
                intent=deterministic,
                score=(
                    DETERMINISTIC_AMBIGUOUS_SCORE
                    if deterministic == AgentIntent.APPOINTMENT_AMBIGUOUS
                    else DETERMINISTIC_STRONG_SCORE
                ),
                source="deterministic",
            )
        )

    try:
        embedding_matches = rank_intents_by_embedding(message, settings=settings)
    except (AIProviderError, ValueError):
        embedding_matches = []
    candidates.extend(
        IntentCandidate(
            intent=match.intent,
            score=match.similarity,
            source="embedding",
            margin=match.margin,
        )
        for match in embedding_matches[:3]
        if match.similarity >= settings.intent_embeddings_min_similarity
    )

    llm_candidate = _llm_candidate(message, settings)
    if llm_candidate is not None:
        candidates.append(llm_candidate)

    if not candidates:
        return IntentDecision(
            intent=deterministic,
            source="deterministic_fallback",
            score=0.0,
            margin=0.0,
            candidates=(),
            deterministic_intent=deterministic,
        )

    ranked = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    best = ranked[0]
    second_score = ranked[1].score if len(ranked) > 1 else 0.0
    decision_margin = best.score - second_score
    if (
        best.score >= settings.intent_decision_min_score
        and decision_margin >= settings.intent_decision_margin
    ):
        return IntentDecision(
            intent=best.intent,
            source=best.source,
            score=best.score,
            margin=decision_margin,
            candidates=tuple(ranked),
            deterministic_intent=deterministic,
        )

    fallback = _deterministic_fallback_candidate(deterministic)
    return IntentDecision(
        intent=fallback.intent,
        source=f"{fallback.source}_low_margin",
        score=fallback.score,
        margin=decision_margin,
        candidates=tuple(ranked),
        deterministic_intent=deterministic,
    )


def _deterministic_fallback_candidate(intent: AgentIntent) -> IntentCandidate:
    return IntentCandidate(
        intent=intent,
        score=(
            0.0
            if intent == AgentIntent.GENERAL
            else DETERMINISTIC_AMBIGUOUS_SCORE
            if intent == AgentIntent.APPOINTMENT_AMBIGUOUS
            else DETERMINISTIC_STRONG_SCORE
        ),
        source="deterministic_fallback",
    )


def _llm_candidate(message: str, settings) -> IntentCandidate | None:
    if not settings.intent_classifier_enabled:
        return None

    try:
        completion = build_intent_provider(settings).complete(
            _intent_prompt(message)
        )
        payload = json.loads(_strip_code_fence(completion.content))
    except (AIProviderError, ValueError, TypeError, json.JSONDecodeError):
        return None

    if not isinstance(payload, dict):
        return None

    raw_intent = payload.get("intent")
    confidence = payload.get("confidence")
    if not isinstance(raw_intent, str) or not isinstance(confidence, int | float):
        return None
    if confidence < settings.intent_classifier_confidence_threshold:
        return None

    try:
        intent = AgentIntent(raw_intent)
    except ValueError:
        return None
    return IntentCandidate(
        intent=intent,
        score=float(confidence),
        source="llm_classifier",
    )


def _intent_prompt(message: str) -> str:
    return f"""Classifique a intenção da mensagem do cliente para o GuildBox.

Responda somente JSON válido, sem markdown, no formato:
{{"intent":"...", "confidence":0.0}}

Intenções permitidas:
{ALLOWED_INTENTS}

Definições:
- greeting: cumprimento simples.
- thanks: agradecimento.
- farewell: despedida.
- acknowledgement: confirmação curta ou fechamento sem nova pergunta, como ok,
  certo, tá certo, beleza ou entendi.
- clarification_request: cliente diz que não entendeu ou pede explicação melhor.
- agent_identity_question: pergunta se o atendimento é virtual, robô, IA ou humano.
- appointment_info_question: pergunta sobre como funciona agenda, ordem de chegada
  ou horário marcado.
- appointment_create_request: pedido claro para marcar/agendar/reservar um horário.
- appointment_status_question: pergunta sobre agendamento já feito ou confirmado.
- appointment_ambiguous: menciona agenda, horário ou vaga sem deixar claro se quer
  informação ou marcação.
- human_request: pede humano, atendente ou pessoa.
- general: qualquer outro assunto.

Regras:
- Não execute ações.
- Não responda ao cliente.
- Se estiver em dúvida, use appointment_ambiguous ou general com baixa confiança.
- Diferencie pergunta informativa de pedido operacional.

Mensagem:
{json.dumps(message[:1000], ensure_ascii=False)}
"""


def _strip_code_fence(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = stripped.removeprefix("```json").removeprefix("```").strip()
        if stripped.endswith("```"):
            stripped = stripped.removesuffix("```").strip()
    return stripped
