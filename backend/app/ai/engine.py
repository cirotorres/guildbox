"""AI Engine do Playground: retrieval, contexto, modelo e validação segura."""

import uuid
from time import monotonic_ns

from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
from app.agents.models import Agent
from app.ai import context_builder, instant_responses, retrieval, usage, validator
from app.ai.models import AIUsageOrigin
from app.ai.provider import AIProvider, AIProviderError, build_ai_provider
from app.ai.schemas import (
    AIEngineResult,
    PlaygroundResponse,
    PlaygroundSource,
    PlaygroundSourceKind,
)
from app.companies.models import Company
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.knowledge import repository as knowledge_repository
from app.scheduling import policy as scheduling_policy


def get_ai_provider() -> AIProvider:
    return build_ai_provider()


def run_playground(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    message: str,
) -> PlaygroundResponse:
    """Executa uma simulação efêmera; não toca em canais nem histórico."""
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")

    result = run_for_agent(
        db,
        company,
        agent,
        message,
        history=[],
        usage_origin=AIUsageOrigin.PLAYGROUND,
    )
    return PlaygroundResponse(
        answer=result.answer,
        needs_human=result.needs_human,
        sources=result.sources,
        warnings=result.warnings,
    )


def run_for_agent(
    db: Session,
    company: Company,
    agent: Agent,
    message: str,
    *,
    history: list[dict[str, str]],
    usage_origin: AIUsageOrigin = AIUsageOrigin.CONVERSATION,
    conversation_id: uuid.UUID | None = None,
    inbound_message_id: uuid.UUID | None = None,
) -> AIEngineResult:
    """Pipeline compartilhado; persistência e entrega pertencem ao chamador."""
    if agent.company_id != company.id:
        raise NotFoundError("Funcionário Virtual não encontrado.")

    instant_answer = instant_responses.answer_if_instant(agent, message)
    if instant_answer is not None:
        return AIEngineResult(
            answer=instant_answer,
            needs_human=False,
            sources=[],
            warnings=[],
        )

    if (
        agent.appointments_enabled
        and scheduling_policy.looks_like_scheduling_request(message)
    ):
        return AIEngineResult(
            answer=scheduling_policy.APPOINTMENT_AI_GUARDRAIL_MESSAGE,
            needs_human=False,
            sources=[],
            warnings=["appointment_guardrail"],
        )

    settings = get_settings()
    structured = retrieval.search_structured_knowledge(
        db,
        company,
        agent.id,
        message,
        limit=settings.ai_structured_max_items,
    )
    evidence = structured.evidence

    if not evidence:
        try:
            document_results = retrieval.search_documents(
                db,
                company,
                agent.id,
                message,
                limit=settings.ai_retrieval_top_k,
                min_score=settings.ai_retrieval_min_score,
            )
        except retrieval.RetrievalUnavailableError:
            return AIEngineResult(
                answer=validator.SAFE_FALLBACK,
                needs_human=True,
                sources=structured.rules,
                warnings=["retrieval_unavailable"],
            )
        base_names = {
            base.id: base.name
            for base in knowledge_repository.list_for_agent(db, company.id, agent.id)
        }
        evidence = [
            retrieval.document_result_to_source(
                result, base_names.get(result.knowledge_base_id, "Base associada")
            )
            for result in document_results
        ]

    if not evidence:
        result = validator.validate_answer(
            "", has_evidence=False, max_characters=settings.ai_answer_max_characters
        )
        return AIEngineResult(
            answer=result.answer,
            needs_human=result.needs_human,
            sources=structured.rules,
            warnings=[result.warning] if result.warning else [],
        )

    direct_faq_answer = _direct_faq_answer(message, evidence)
    if direct_faq_answer is not None:
        answer, source = direct_faq_answer
        return AIEngineResult(
            answer=answer,
            needs_human=False,
            sources=[source],
            warnings=[],
        )

    built = context_builder.build_agent_context(
        agent,
        message,
        structured.rules,
        evidence,
        max_characters=settings.ai_context_max_characters,
        history=history,
    )
    usage_record = usage.start(
        db,
        company_id=company.id,
        agent_id=agent.id,
        origin=usage_origin,
        provider=settings.ai_provider,
        model=settings.ollama_chat_model,
        conversation_id=conversation_id,
        inbound_message_id=inbound_message_id,
    )
    started_ns = monotonic_ns()
    try:
        completion = get_ai_provider().complete(built.prompt)
    except (AIProviderError, ValueError):
        usage.fail(
            db,
            usage_record,
            failure_code="provider_unavailable",
            measured_duration_ms=_elapsed_ms(started_ns),
        )
        price_fallback = _catalog_price_fallback(message, evidence)
        if price_fallback is not None:
            answer, fallback_sources = price_fallback
            return AIEngineResult(
                answer=answer,
                needs_human=False,
                sources=[*structured.rules, *fallback_sources],
                warnings=["provider_unavailable", "catalog_price_fallback"],
                usage_record_id=usage_record.id,
            )
        return AIEngineResult(
            answer=validator.SAFE_FALLBACK,
            needs_human=True,
            sources=built.sources,
            warnings=["provider_unavailable"],
            usage_record_id=usage_record.id,
        )

    usage.succeed(
        db,
        usage_record,
        completion,
        measured_duration_ms=_elapsed_ms(started_ns),
    )

    result = validator.validate_answer(
        completion.content,
        has_evidence=True,
        max_characters=settings.ai_answer_max_characters,
    )
    if (
        result.needs_human
        or result.warning == validator.HUMAN_OFFER_WARNING
    ) and direct_faq_answer is not None:
        answer, source = direct_faq_answer
        return AIEngineResult(
            answer=answer,
            needs_human=False,
            sources=[source],
            warnings=[],
            usage_record_id=usage_record.id,
        )
    return AIEngineResult(
        answer=result.answer,
        needs_human=result.needs_human,
        sources=built.sources,
        warnings=[result.warning] if result.warning else [],
        usage_record_id=usage_record.id,
    )


def _elapsed_ms(started_ns: int) -> int:
    return max(0, (monotonic_ns() - started_ns) // 1_000_000)


def _direct_faq_answer(
    message: str,
    evidence: list[PlaygroundSource],
) -> tuple[str, PlaygroundSource] | None:
    if retrieval.looks_like_price_query(message):
        return None
    source = next(
        (
            item
            for index, item in enumerate(evidence)
            if index == 0
            and item.kind is PlaygroundSourceKind.FAQ
            and (item.score or 0) >= 0.70
        ),
        None,
    )
    if source is None:
        return None
    marker = "Resposta:"
    if marker not in source.excerpt:
        return None
    answer = source.excerpt.split(marker, 1)[1].strip()
    return (answer, source) if answer else None


def _catalog_price_fallback(
    message: str,
    evidence: list[PlaygroundSource],
) -> tuple[str, list[PlaygroundSource]] | None:
    if not retrieval.looks_like_price_query(message):
        return None

    catalog_sources = [
        source for source in evidence
        if source.kind in {PlaygroundSourceKind.PRODUCT, PlaygroundSourceKind.SERVICE}
        and (source.score or 0) >= 0.60
    ][:3]
    if not catalog_sources:
        return None

    items = [
        _catalog_price_line(source)
        for source in catalog_sources
    ]
    items = [item for item in items if item]
    if not items:
        return None

    if len(items) == 1:
        answer = f"Tenho sim. {items[0]}."
    else:
        answer = "Tenho sim. " + " ".join(
            f"{index + 1}. {item}." for index, item in enumerate(items)
        )
    return answer, catalog_sources


def _catalog_price_line(source: PlaygroundSource) -> str | None:
    price = _excerpt_field(source.excerpt, "Preço")
    if not price:
        return None
    name = _excerpt_field(source.excerpt, "Nome") or source.title
    return f"{name}: {price}"


def _excerpt_field(excerpt: str, field: str) -> str | None:
    prefix = f"{field}:"
    for line in excerpt.splitlines():
        if line.startswith(prefix):
            value = line.removeprefix(prefix).strip()
            return value or None
    return None
