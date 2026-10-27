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
from app.companies.models import Company, CompanyProfile
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.knowledge import catalog_lookup
from app.knowledge import repository as knowledge_repository
from app.knowledge.pricing import format_price
from app.scheduling import policy as scheduling_policy

_CATALOG_KINDS = {PlaygroundSourceKind.PRODUCT, PlaygroundSourceKind.SERVICE}
_FALLBACK_ITEMS = 3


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

    if get_settings().agent_router == "llm":
        result = _run_playground_with_planner(db, company, agent, message)
    else:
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


def _run_playground_with_planner(
    db: Session, company: Company, agent: Agent, message: str
) -> AIEngineResult:
    """Playground com AGENT_ROUTER=llm: mesma decisão de rota, sem conversa nem reserva.

    Sem histórico nem estado (o Playground é efêmero). A rota `scheduling`
    não abre agenda aqui: responde com o guardrail de agenda.
    """
    from decimal import Decimal

    from app.agent_runtime import planner, replies
    from app.agent_runtime.guardrails import is_explicit_human_request
    from app.agent_runtime.planner import PlannerRoute

    if is_explicit_human_request(message):
        return _fixed_result(replies.HUMAN_HANDOFF_MESSAGE, ["human_requested"], needs_human=True)
    profile = db.get(CompanyProfile, company.id)
    outcome = planner.plan_turn(
        planner.PlannerInput(
            message=message,
            history=[],
            state=planner.PlannerState(False, None, None),
            business_name=(profile.public_name if profile is not None else None)
            or company.name,
            catalog_hint=catalog_lookup.catalog_terms(db, company, agent),
            appointments_enabled=agent.appointments_enabled,
        ),
        usage_context=planner.PlannerUsageContext(
            db=db, company_id=company.id, agent_id=agent.id
        ),
    )
    decision = outcome.decision
    if decision is None:
        result = run_for_agent(
            db, company, agent, message, history=[], usage_origin=AIUsageOrigin.PLAYGROUND
        )
        return result.model_copy(
            update={
                "warnings": [
                    *result.warnings,
                    "router_source:fallback",
                    f"router_fallback:{outcome.error_code}",
                ]
            }
        )

    route_warnings = [f"router:{decision.route.value}", "router_source:llm"]
    signal = decision.scheduling_signal
    if decision.route in (PlannerRoute.HUMAN, PlannerRoute.HUMAN_OFFER_REPLY):
        result = _fixed_result(replies.HUMAN_HANDOFF_MESSAGE, ["human_requested"], True)
    elif decision.route == PlannerRoute.SOCIAL:
        result = _fixed_result(replies.social_reply(decision.social_kind or "greeting", agent))
    elif decision.route == PlannerRoute.CLARIFY:
        result = _fixed_result(replies.CLARIFICATION_MESSAGE, ["intent_clarification_required"])
    elif decision.route == PlannerRoute.SCHEDULING and (
        signal is None or signal.operation != "info"
    ):
        result = (
            _fixed_result(
                scheduling_policy.APPOINTMENT_AI_GUARDRAIL_MESSAGE, ["appointment_guardrail"]
            )
            if agent.appointments_enabled
            else _fixed_result(
                scheduling_policy.APPOINTMENT_DISABLED_MESSAGE, ["appointment_disabled"], True
            )
        )
    else:
        payload = decision.catalog_query if decision.route == PlannerRoute.CATALOG else None
        catalog_query = None
        if decision.route == PlannerRoute.CATALOG:
            catalog_query = catalog_lookup.CatalogLookupQuery(
                text=payload.text if payload else None,
                kind=payload.kind if payload else None,
                category=payload.category if payload else None,
                max_price=(
                    Decimal(str(payload.max_price))
                    if payload and payload.max_price is not None
                    else None
                ),
                min_price=(
                    Decimal(str(payload.min_price))
                    if payload and payload.min_price is not None
                    else None
                ),
                sort=(payload.sort if payload and payload.sort else "relevance"),
            )
        result = run_for_agent(
            db,
            company,
            agent,
            message,
            history=[],
            usage_origin=AIUsageOrigin.PLAYGROUND,
            retrieval_query=decision.retrieval_query,
            catalog_query=catalog_query,
            planner_routed=True,
        )
    return result.model_copy(update={"warnings": [*result.warnings, *route_warnings]})


def _fixed_result(
    answer: str, warnings: list[str] | None = None, needs_human: bool = False
) -> AIEngineResult:
    return AIEngineResult(
        answer=answer, needs_human=needs_human, sources=[], warnings=warnings or []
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
    retrieval_query: str | None = None,
    catalog_query: catalog_lookup.CatalogLookupQuery | None = None,
    planner_routed: bool = False,
) -> AIEngineResult:
    """Pipeline compartilhado; persistência e entrega pertencem ao chamador.

    Com `planner_routed=True` (spec 0008) o planner já decidiu a rota: não há
    resposta instantânea nem guardrail regex de agenda, a busca usa
    `retrieval_query` e o catálogo só é consultado com `catalog_query`.
    """
    if agent.company_id != company.id:
        raise NotFoundError("Funcionário Virtual não encontrado.")

    instant_answer = (
        None if planner_routed else instant_responses.answer_if_instant(agent, message)
    )
    if instant_answer is not None:
        return AIEngineResult(
            answer=instant_answer,
            needs_human=False,
            sources=[],
            warnings=[],
        )

    if (
        not planner_routed
        and agent.appointments_enabled
        and scheduling_policy.looks_like_scheduling_request(message)
    ):
        return AIEngineResult(
            answer=scheduling_policy.APPOINTMENT_AI_GUARDRAIL_MESSAGE,
            needs_human=False,
            sources=[],
            warnings=["appointment_guardrail"],
        )

    settings = get_settings()
    profile = db.get(CompanyProfile, company.id)
    try:
        found = retrieval.search_knowledge(
            db,
            company,
            agent,
            retrieval_query or message,
            limit=settings.ai_structured_max_items,
        )
    except retrieval.RetrievalUnavailableError:
        return AIEngineResult(
            answer=validator.SAFE_FALLBACK,
            needs_human=True,
            sources=[],
            warnings=["retrieval_unavailable"],
        )
    evidence = found.sources
    warnings = list(found.warnings)

    # Spec 0006 §4: preço, duração e disponibilidade saem da tabela.
    if catalog_query is None and not planner_routed:
        catalog_query = catalog_lookup.query_from_message(
            message, catalog_terms=catalog_lookup.catalog_terms(db, company, agent)
        )
    catalog_items = (
        catalog_lookup.lookup(db, company, agent, catalog_query) if catalog_query else []
    )
    if catalog_items:
        evidence = [source for source in evidence if source.kind not in _CATALOG_KINDS]
    catalog_sources = _catalog_item_sources(db, company, catalog_items)

    # Spec 0005 §4.4-5: o Perfil publicado conta como evidência institucional.
    has_ficha = bool(context_builder.render_ficha(agent, profile))
    if not evidence and not catalog_items and not has_ficha:
        result = validator.validate_answer(
            "", has_evidence=False, max_characters=settings.ai_answer_max_characters
        )
        return AIEngineResult(
            answer=result.answer,
            needs_human=result.needs_human,
            sources=[],
            warnings=[*warnings, result.warning] if result.warning else warnings,
        )

    built = context_builder.build_agent_messages(
        agent,
        profile,
        message,
        evidence,
        history,
        budgets=context_builder.ContextBudgets.from_total(settings.ai_context_max_characters),
        company_name=company.name,
        catalog_items=catalog_items,
    )
    sources = [*catalog_sources, *built.sources]
    warnings.extend(built.warnings)
    usage_record = usage.start(
        db,
        company_id=company.id,
        agent_id=agent.id,
        origin=usage_origin,
        provider=settings.ai_provider,
        model=settings.ollama_chat_model,
        conversation_id=conversation_id,
        inbound_message_id=inbound_message_id,
        prompt_characters=sum(len(item.content) for item in built.messages),
        evidence_count=len(sources),
    )
    started_ns = monotonic_ns()
    try:
        completion = get_ai_provider().chat(built.messages)
    except (AIProviderError, ValueError):
        usage.fail(
            db,
            usage_record,
            failure_code="provider_unavailable",
            measured_duration_ms=_elapsed_ms(started_ns),
        )
        return _provider_unavailable_result(
            evidence, catalog_items, catalog_sources, sources, warnings, usage_record.id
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
        agent=agent,
    )
    return AIEngineResult(
        answer=result.answer,
        needs_human=result.needs_human,
        sources=sources,
        warnings=[*warnings, result.warning] if result.warning else warnings,
        usage_record_id=usage_record.id,
    )


def _provider_unavailable_result(
    evidence: list[PlaygroundSource],
    catalog_items: list[catalog_lookup.CatalogLookupItem],
    catalog_sources: list[PlaygroundSource],
    sources: list[PlaygroundSource],
    warnings: list[str],
    usage_record_id: uuid.UUID,
) -> AIEngineResult:
    """Sem modelo: FAQ forte literal, depois preço do catálogo, depois humano."""
    faq_fallback = _faq_literal_fallback(evidence)
    if faq_fallback is not None:
        answer, source = faq_fallback
        return AIEngineResult(
            answer=answer,
            needs_human=False,
            sources=[source],
            warnings=[*warnings, "provider_unavailable", "faq_direct_fallback"],
            usage_record_id=usage_record_id,
        )
    price_fallback = _catalog_price_fallback(catalog_items)
    if price_fallback is not None:
        return AIEngineResult(
            answer=price_fallback,
            needs_human=False,
            sources=catalog_sources[:_FALLBACK_ITEMS],
            warnings=[*warnings, "provider_unavailable", "catalog_price_fallback"],
            usage_record_id=usage_record_id,
        )
    return AIEngineResult(
        answer=validator.SAFE_FALLBACK,
        needs_human=True,
        sources=sources,
        warnings=[*warnings, "provider_unavailable"],
        usage_record_id=usage_record_id,
    )


def _elapsed_ms(started_ns: int) -> int:
    return max(0, (monotonic_ns() - started_ns) // 1_000_000)


def _faq_literal_fallback(
    evidence: list[PlaygroundSource],
) -> tuple[str, PlaygroundSource] | None:
    """Usado só após falha do provedor: a melhor fonte é uma FAQ forte."""
    if not evidence:
        return None
    source = evidence[0]
    if source.kind is not PlaygroundSourceKind.FAQ or (source.score or 0) < 0.70:
        return None
    marker = "Resposta:"
    if marker not in source.excerpt:
        return None
    answer = source.excerpt.split(marker, 1)[1].strip()
    return (answer, source) if answer else None


def _catalog_price_fallback(items: list[catalog_lookup.CatalogLookupItem]) -> str | None:
    """Itens tipados da consulta, sem parse de texto (spec 0006 §4)."""
    lines = [_catalog_item_line(item) for item in items[:_FALLBACK_ITEMS]]
    if not lines:
        return None
    if len(lines) == 1:
        return f"Tenho sim. {lines[0]}."
    return "Tenho sim. " + " ".join(f"{index + 1}. {line}." for index, line in enumerate(lines))


def _catalog_item_line(item: catalog_lookup.CatalogLookupItem) -> str:
    line = f"{item.name}: {format_price(item.price_mode, item.price_amount, item.currency)}"
    if item.kind == "service" and item.duration_minutes:
        line += f" · {item.duration_minutes} min"
    return line


def _catalog_item_sources(
    db: Session, company: Company, items: list[catalog_lookup.CatalogLookupItem]
) -> list[PlaygroundSource]:
    if not items:
        return []
    base_names = {
        base.id: base.name
        for base in knowledge_repository.list_by_company(db, company.id)
    }
    return [
        PlaygroundSource(
            kind=PlaygroundSourceKind(item.kind),
            source_id=item.knowledge_id,
            knowledge_base_id=item.knowledge_base_id,
            knowledge_base_name=base_names.get(item.knowledge_base_id, "Base associada"),
            title=item.name,
            excerpt=_catalog_item_line(item),
            score=item.score,
        )
        for item in items
    ]
