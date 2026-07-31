"""Classificação opcional de intenção por modelo pequeno."""

import json
from dataclasses import dataclass
from enum import StrEnum

from app.agent_runtime.intent_embeddings import rank_intents_by_embedding
from app.agent_runtime.intents import (
    AgentIntent,
    can_short_circuit_low_risk_intent,
    detect_intent,
)
from app.ai.provider import AIProviderError, build_intent_provider
from app.core.config import get_settings

ALLOWED_INTENTS = ", ".join(intent.value for intent in AgentIntent)
DETERMINISTIC_STRONG_SCORE = 0.88
DETERMINISTIC_AMBIGUOUS_SCORE = 0.56
GLOBAL_MIN_SCORE = 0.70
GLOBAL_MARGIN = 0.04


class IntentSource(StrEnum):
    DETERMINISTIC_LOCKED = "deterministic_locked"
    DETERMINISTIC_STRONG = "deterministic_strong"
    DETERMINISTIC_WEAK = "deterministic_weak"
    EMBEDDING = "embedding"
    LLM = "llm_classifier"
    DETERMINISTIC_FALLBACK = "deterministic_fallback"
    POLICY_FALLBACK = "policy_fallback"


@dataclass(frozen=True)
class SourceCalibration:
    weight: float
    floor: float


@dataclass(frozen=True)
class IntentPolicy:
    min_score: float
    min_margin: float
    fallback_intent: AgentIntent


SOURCE_CALIBRATION = {
    IntentSource.DETERMINISTIC_LOCKED: SourceCalibration(weight=1.00, floor=0.85),
    IntentSource.DETERMINISTIC_STRONG: SourceCalibration(weight=1.00, floor=0.85),
    IntentSource.DETERMINISTIC_WEAK: SourceCalibration(weight=0.80, floor=0.65),
    IntentSource.EMBEDDING: SourceCalibration(weight=0.90, floor=0.72),
    IntentSource.LLM: SourceCalibration(weight=0.82, floor=0.70),
}

INTENT_POLICIES = {
    AgentIntent.APPOINTMENT_CREATE_REQUEST: IntentPolicy(
        min_score=0.82,
        min_margin=0.08,
        fallback_intent=AgentIntent.CLARIFICATION_REQUIRED,
    ),
    AgentIntent.APPOINTMENT_STATUS_QUESTION: IntentPolicy(
        min_score=0.78,
        min_margin=0.06,
        fallback_intent=AgentIntent.CLARIFICATION_REQUIRED,
    ),
    AgentIntent.APPOINTMENT_AMBIGUOUS: IntentPolicy(
        min_score=1.01,
        min_margin=1.01,
        fallback_intent=AgentIntent.CLARIFICATION_REQUIRED,
    ),
    AgentIntent.HUMAN_REQUEST: IntentPolicy(
        min_score=0.85,
        min_margin=0.10,
        fallback_intent=AgentIntent.CLARIFICATION_REQUIRED,
    ),
}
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
    raw_score: float | None = None


@dataclass(frozen=True)
class IntentDecision:
    intent: AgentIntent
    source: str
    score: float
    margin: float
    candidates: tuple[IntentCandidate, ...]
    deterministic_intent: AgentIntent
    llm_would_be_called: bool = False


def classify_intent(message: str) -> AgentIntent:
    """Classifica intenção com camadas baratas antes do LLM opcional."""
    return classify_intent_decision(message).intent


def classify_intent_decision(message: str, *, allow_llm: bool = True) -> IntentDecision:
    """Classifica intenção com candidatos pontuados e fallback auditável."""
    deterministic = detect_intent(message)
    if _can_lock_deterministic_intent(message, deterministic):
        locked = _candidate(
            deterministic,
            1.0,
            IntentSource.DETERMINISTIC_LOCKED,
            margin=1.0,
        )
        return IntentDecision(
            intent=locked.intent,
            source=locked.source,
            score=locked.score,
            margin=1.0,
            candidates=(locked,),
            deterministic_intent=deterministic,
        )

    settings = get_settings()
    candidates: list[IntentCandidate] = []
    if deterministic != AgentIntent.GENERAL:
        source = (
            IntentSource.DETERMINISTIC_WEAK
            if deterministic == AgentIntent.APPOINTMENT_AMBIGUOUS
            else IntentSource.DETERMINISTIC_STRONG
        )
        raw_score = (
            DETERMINISTIC_AMBIGUOUS_SCORE
            if deterministic == AgentIntent.APPOINTMENT_AMBIGUOUS
            else DETERMINISTIC_STRONG_SCORE
        )
        candidates.append(_candidate(deterministic, raw_score, source))

    try:
        embedding_matches = rank_intents_by_embedding(message, settings=settings)
    except (AIProviderError, ValueError):
        embedding_matches = []
    candidates.extend(
        _candidate(
            match.intent,
            match.similarity,
            IntentSource.EMBEDDING,
            margin=match.margin,
        )
        for match in embedding_matches[:3]
        if match.similarity >= settings.intent_embeddings_min_similarity
    )

    early_decision = _decide_from_candidates(
        candidates,
        deterministic,
        min_score=settings.intent_decision_min_score,
        min_margin=settings.intent_decision_margin,
    )
    if early_decision is not None:
        return early_decision

    if not allow_llm:
        return _fallback_decision(
            candidates,
            deterministic,
            llm_would_be_called=True,
        )

    llm_candidate = _llm_candidate(message, settings)
    if llm_candidate is not None:
        candidates.append(llm_candidate)

    late_decision = _decide_from_candidates(
        candidates,
        deterministic,
        min_score=settings.intent_decision_min_score,
        min_margin=settings.intent_decision_margin,
    )
    if late_decision is not None:
        return late_decision

    return _fallback_decision(candidates, deterministic)


def _candidate(
    intent: AgentIntent,
    raw_score: float,
    source: IntentSource,
    *,
    margin: float | None = None,
) -> IntentCandidate:
    return IntentCandidate(
        intent=intent,
        score=_calibrate_score(raw_score, source),
        source=source.value,
        margin=margin,
        raw_score=raw_score,
    )


def _calibrate_score(raw_score: float, source: IntentSource) -> float:
    calibration = SOURCE_CALIBRATION[source]
    if raw_score < calibration.floor:
        return 0.0
    return min(1.0, raw_score * calibration.weight)


def _decide_from_candidates(
    candidates: list[IntentCandidate],
    deterministic: AgentIntent,
    *,
    min_score: float,
    min_margin: float,
) -> IntentDecision | None:
    ranked = _rank_candidates(candidates)
    if not ranked:
        return None

    best = ranked[0]
    second_score = ranked[1].score if len(ranked) > 1 else 0.0
    decision_margin = best.score - second_score
    policy = _policy_for_intent(best.intent, min_score=min_score, min_margin=min_margin)
    if best.score >= policy.min_score and decision_margin >= policy.min_margin:
        return IntentDecision(
            intent=best.intent,
            source=best.source,
            score=best.score,
            margin=decision_margin,
            candidates=tuple(ranked),
            deterministic_intent=deterministic,
        )
    return None


def _fallback_decision(
    candidates: list[IntentCandidate],
    deterministic: AgentIntent,
    *,
    llm_would_be_called: bool = False,
) -> IntentDecision:
    ranked = _rank_candidates(candidates)
    best = ranked[0] if ranked else None
    second_score = ranked[1].score if len(ranked) > 1 else 0.0
    decision_margin = (best.score - second_score) if best is not None else 0.0
    fallback = _fallback_candidate(best.intent if best is not None else deterministic)
    if (
        deterministic != AgentIntent.GENERAL
        and deterministic != AgentIntent.APPOINTMENT_AMBIGUOUS
        and any(candidate.intent == deterministic for candidate in ranked)
    ):
        fallback = _deterministic_fallback_candidate(deterministic)
    return IntentDecision(
        intent=fallback.intent,
        source=f"{fallback.source}_uncertain",
        score=fallback.score,
        margin=decision_margin,
        candidates=tuple(ranked),
        deterministic_intent=deterministic,
        llm_would_be_called=llm_would_be_called,
    )


def _rank_candidates(candidates: list[IntentCandidate]) -> list[IntentCandidate]:
    return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)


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
        source=IntentSource.DETERMINISTIC_FALLBACK.value,
        raw_score=(
            0.0
            if intent == AgentIntent.GENERAL
            else DETERMINISTIC_AMBIGUOUS_SCORE
            if intent == AgentIntent.APPOINTMENT_AMBIGUOUS
            else DETERMINISTIC_STRONG_SCORE
        ),
    )


def _fallback_candidate(intent: AgentIntent) -> IntentCandidate:
    policy = _policy_for_intent(
        intent,
        min_score=GLOBAL_MIN_SCORE,
        min_margin=GLOBAL_MARGIN,
    )
    return IntentCandidate(
        intent=policy.fallback_intent,
        score=0.0,
        source=IntentSource.POLICY_FALLBACK.value,
        raw_score=0.0,
    )


def _policy_for_intent(
    intent: AgentIntent,
    *,
    min_score: float,
    min_margin: float,
) -> IntentPolicy:
    return INTENT_POLICIES.get(
        intent,
        IntentPolicy(
            min_score=min_score,
            min_margin=min_margin,
            fallback_intent=AgentIntent.GENERAL,
        ),
    )


def _can_lock_deterministic_intent(message: str, intent: AgentIntent) -> bool:
    if intent not in LOCKED_DETERMINISTIC_INTENTS:
        return False
    if intent in {
        AgentIntent.GREETING,
        AgentIntent.THANKS,
        AgentIntent.FAREWELL,
        AgentIntent.ACKNOWLEDGEMENT,
        AgentIntent.CLARIFICATION_REQUEST,
    }:
        return can_short_circuit_low_risk_intent(message, intent)
    return True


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
        score=_calibrate_score(float(confidence), IntentSource.LLM),
        source=IntentSource.LLM.value,
        raw_score=float(confidence),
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
- clarification_required: use somente quando a mensagem estiver ambígua demais
  para escolher uma intenção com segurança.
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
- Se estiver em dúvida entre ação e dúvida, use clarification_required.
- Use appointment_ambiguous apenas quando a mensagem menciona agenda/horário,
  mas ainda não permite decidir se é informação ou ação.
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
