"""Orquestra uma resposta do Agent sem conhecer entrega por canal."""

from dataclasses import replace
from decimal import Decimal
from time import monotonic_ns

from sqlalchemy.orm import Session

from app.agent_runtime import planner, replies, tools
from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnContext,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.guardrails import is_explicit_human_request
from app.agent_runtime.planner import (
    PlannerDecision,
    PlannerInput,
    PlannerRoute,
    PlannerState,
    PlannerUsageContext,
)
from app.agent_runtime.scheduling import AppointmentCapabilityV2
from app.agents.models import Agent
from app.ai import context_builder, usage, validator
from app.ai import engine as ai_engine
from app.ai.models import AIUsageOrigin
from app.ai.provider import AIProviderError, AIProviderToolsUnsupportedError, ChatMessage
from app.companies.models import Company, CompanyProfile
from app.conversations import service as conversation_service
from app.conversations.models import Conversation, Customer, Message
from app.core.config import get_settings
from app.knowledge import catalog_lookup
from app.scheduling.agent_v2 import sessions as scheduling_agent_sessions

_HISTORY_ROLES = {"customer": "user", "agent": "assistant", "user": "assistant"}


def run_agent_turn(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    history: list[dict[str, str]],
) -> AgentTurnResult:
    """Executa um turno pelo roteador configurado em `AGENT_ROUTER`.

    - `llm` (padrão): guardrails pré → planner → executor por rota; falha do
      planner vira o fallback explícito `planner_failure_result`;
    - `tools`: o modelo principal planeja com ferramentas e cai no `llm`
      quando não as suporta.

    Nenhuma capability persiste mensagem outbound nem envia pelo canal.
    """
    router = get_settings().agent_router
    if router == "tools":
        return _run_tools_turn(
            db,
            company,
            customer=customer,
            conversation=conversation,
            inbound_message=inbound_message,
            agent=agent,
            history=history,
        )
    return _run_llm_router_turn(
        db,
        company,
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        agent=agent,
        history=history,
    )


def _run_llm_router_turn(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    history: list[dict[str, str]],
) -> AgentTurnResult:
    message = inbound_message.content
    # Guardrails pré, determinísticos e baratos: não chamam o planner.
    guarded = _pre_planner_guardrails(message)
    if guarded is not None:
        return guarded

    settings = get_settings()
    human_offer_pending = conversation_service.has_pending_human_offer(
        db, company, conversation
    )
    session = scheduling_agent_sessions.get_active(db, company, conversation)
    profile = db.get(CompanyProfile, company.id)
    outcome = planner.plan_turn(
        PlannerInput(
            message=message,
            history=planner_history(history),
            state=PlannerState(
                human_offer_pending=human_offer_pending,
                scheduling_session_state=str(session.status) if session is not None else None,
                scheduling_memory_summary=_memory_summary(session),
            ),
            business_name=(profile.public_name if profile is not None else None)
            or company.name,
            catalog_hint=catalog_lookup.catalog_terms(db, company, agent),
            appointments_enabled=agent.appointments_enabled,
        ),
        settings=settings,
        usage_context=PlannerUsageContext(
            db=db,
            company_id=company.id,
            agent_id=agent.id,
            conversation_id=conversation.id,
            inbound_message_id=inbound_message.id,
        ),
    )
    if outcome.decision is None:
        return planner_failure_result(outcome.error_code)

    decision = outcome.decision
    context = AgentTurnContext(
        db=db,
        company=company,
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        agent=agent,
        history=history,
        planner=decision,
    )
    result = _execute_route(context, decision, human_offer_pending=human_offer_pending)
    return _with_warnings(result, [f"router:{decision.route.value}", "router_source:llm"])


_TOOLS_INSTRUCTIONS = """[FERRAMENTAS]
- Para preço, duração ou disponibilidade de produtos e serviços, chame
  lookup_catalog; nunca informe valores sem ela.
- Para qualquer informação sobre a empresa (endereço, horários, pagamento,
  políticas, serviços), chame search_knowledge; sem ferramenta, não afirme fatos.
- Em resposta factual, use frases completas dos textos retornados por
  search_knowledge, sem acrescentar informações. Para catálogo com preço fixo
  e duração, use "O <nome> custa <preço> e leva <duração> minutos."; com preço
  fixo sem duração, "O <nome> custa <preço>.". Sem suporte textual suficiente,
  responda com [NEEDS_HUMAN].
- Se o cliente quiser marcar, consultar ou cancelar um horário, ou perguntar
  como funciona o agendamento, ou se houver sessão de agenda aberta e a
  mensagem continuar a agenda, chame open_scheduling, mesmo sem todos os
  dados: não pergunte serviço, data ou horário por conta própria.
- Sem sessão de agenda aberta, pergunta solta sobre "horário" ou "vaga" que
  não diz se é para marcar ou para saber o funcionamento é ambígua: pergunte
  o que a pessoa precisa, sem ferramenta.
- Se o cliente pedir uma pessoa, chame request_human.
- Se houver oferta de humano pendente e o cliente aceitar ou recusar, chame
  reply_human_offer (não request_human).
- Saudação, agradecimento, despedida, confirmação, pergunta sobre quem você é
  ou mensagem ambígua: responda direto, sem ferramenta, só com a etiqueta
  [DIRETA:<tipo>], tipo greeting, thanks, farewell, acknowledgement, identity,
  clarification_request ou clarify (ambígua). Ex.: [DIRETA:greeting]"""


def _run_tools_turn(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    history: list[dict[str, str]],
) -> AgentTurnResult:
    """Modo `tools` (spec 0009): o modelo principal planeja e responde.

    Até `AGENT_ROUTER_MAX_TOOL_ROUNDS` rodadas de ferramentas; ação terminal
    encerra o turno sem nova chamada. Modelo sem `tools` ou falha do provedor
    caem no modo `llm` no mesmo turno (`router_fallback:<código>`).
    """
    turn_args = {
        "customer": customer,
        "conversation": conversation,
        "inbound_message": inbound_message,
        "agent": agent,
        "history": history,
    }
    message = inbound_message.content
    guarded = _pre_planner_guardrails(message)
    if guarded is not None:
        return guarded

    settings = get_settings()
    human_offer_pending = conversation_service.has_pending_human_offer(
        db, company, conversation
    )
    session = scheduling_agent_sessions.get_active(db, company, conversation)
    profile = db.get(CompanyProfile, company.id)
    context = AgentTurnContext(
        db=db,
        company=company,
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        agent=agent,
        history=history,
    )
    toolbox = tools.ToolSession(context, human_offer_pending=human_offer_pending)
    state = (
        f"\nESTADO: oferta de humano pendente: {'sim' if human_offer_pending else 'não'}; "
        f"sessão de agenda: {session.status if session is not None else 'nenhuma'}; "
        f"agendamento habilitado: {'sim' if agent.appointments_enabled else 'não'}"
    )
    built = context_builder.build_agent_messages(
        agent,
        profile,
        message,
        [],
        history,
        budgets=context_builder.ContextBudgets.from_total(settings.ai_context_max_characters),
        company_name=company.name,
        extra_system=_TOOLS_INSTRUCTIONS + state,
    )
    messages = list(built.messages)
    warnings = ["router_source:tools", *built.warnings]
    used_tools: list[str] = []
    provider = ai_engine.get_ai_provider()
    schemas = tools.tool_schemas()
    max_rounds = settings.agent_router_max_tool_rounds
    for round_index in range(max_rounds + 1):
        record = usage.start(
            db,
            company_id=company.id,
            agent_id=agent.id,
            origin=AIUsageOrigin.CONVERSATION,
            provider=settings.ai_provider,
            model=settings.ollama_chat_model,
            conversation_id=conversation.id,
            inbound_message_id=inbound_message.id,
            prompt_characters=sum(len(item.content) for item in messages),
            evidence_count=len(toolbox.sources),
        )
        started_ns = monotonic_ns()
        try:
            completion = provider.chat(messages, tools=schemas)
        except (AIProviderError, ValueError) as exc:
            if isinstance(exc, AIProviderToolsUnsupportedError):
                code = "tools_unsupported"
            else:
                code = "timeout" if planner._is_timeout(exc) else "provider_error"
            usage.fail(
                db, record, failure_code=code, measured_duration_ms=_elapsed_ms(started_ns)
            )
            fallback = _run_llm_router_turn(db, company, **turn_args)
            return _with_warnings(fallback, [f"router_fallback:{code}"])
        usage.succeed(db, record, completion, measured_duration_ms=_elapsed_ms(started_ns))

        if not completion.tool_calls or round_index == max_rounds:
            if completion.tool_calls:
                warnings.append("tool_rounds_exhausted")
            return _tools_final_answer(
                completion.content, agent, toolbox, [*warnings, *used_tools], record.id
            )
        results = toolbox.execute(completion.tool_calls)
        for result in results:
            if result.error is None and f"tool:{result.name}" not in used_tools:
                used_tools.append(f"tool:{result.name}")
        if toolbox.terminal_result is not None:
            return _with_warnings(toolbox.terminal_result.outcome, [*warnings, *used_tools])
        messages.append(
            ChatMessage(
                "assistant", completion.content or "", tool_calls=tuple(completion.tool_calls)
            )
        )
        messages.extend(
            ChatMessage("tool", result.content, tool_name=result.name) for result in results
        )
    raise AssertionError("inalcançável: a última rodada sempre responde")


def _tools_final_answer(
    content: str,
    agent: Agent,
    toolbox: "tools.ToolSession",
    warnings: list[str],
    usage_record_id,
) -> AgentTurnResult:
    """Guardrails pós do modo `tools`.

    Texto livre do modelo exige suporte verificável nas fontes do turno.
    Resposta direta, sem ferramenta, é válida (CA-4) pelo
    contrato `[DIRETA:<tipo>]` e vira o texto fixo do tipo, como a rota
    `social`/`clarify` do modo `llm`: nenhum fato sem evidência chega ao
    cliente. Sem etiqueta nem evidência, oferta de humano.
    """
    direct_kind = _direct_answer_kind(content)
    if direct_kind is not None:
        if direct_kind == "clarify":
            result = _clarification()
        else:
            result = AgentTurnResult(
                kind=AgentTurnKind.AI_RESPONSE,
                answer=replies.social_reply(direct_kind, agent),
                needs_human=False,
                capability=AgentCapabilityKind.AI,
            )
        return replace(
            result,
            warnings=[*result.warnings, f"tools_direct:{direct_kind}", *warnings],
            usage_record_id=usage_record_id,
            ai_called=True,
        )
    if content.strip():
        has_evidence = bool(toolbox.sources)
        validated = validator.validate_answer(
            content,
            has_evidence=has_evidence,
            max_characters=get_settings().ai_answer_max_characters,
            agent=agent,
        )
        if (
            has_evidence
            and validated.warning is None
            and not validator.supported_by_tool_sources(validated.answer, toolbox.sources)
        ):
            validated = validator.ValidatedAnswer(
                validator.HUMAN_OFFER_FALLBACK, False, validator.HUMAN_OFFER_WARNING
            )
            warnings = ["tools_unsupported_claim", *warnings]
        answer, needs_human, warning = validated.answer, validated.needs_human, validated.warning
        if not has_evidence:
            warnings = ["tools_no_evidence", *warnings]
    else:
        answer, needs_human, warning = (
            validator.HUMAN_OFFER_FALLBACK,
            False,
            validator.HUMAN_OFFER_WARNING,
        )
    return AgentTurnResult(
        kind=AgentTurnKind.WAITING_HUMAN if needs_human else AgentTurnKind.AI_RESPONSE,
        answer=answer,
        needs_human=needs_human,
        capability=AgentCapabilityKind.AI,
        warnings=[*([warning] if warning else []), *warnings],
        sources=[source.model_dump(mode="json") for source in toolbox.sources],
        usage_record_id=usage_record_id,
        ai_called=True,
    )


_DIRECT_KINDS = {*replies.SOCIAL_KINDS, "clarify"}


def _direct_answer_kind(content: str) -> str | None:
    """Tipo declarado em `[DIRETA:<tipo>]` (em qualquer posição), se válido.

    A posição não importa para a segurança: com etiqueta, o texto do modelo é
    descartado e sai a resposta fixa do tipo.
    """
    start = content.find("[DIRETA:")
    end = content.find("]", start)
    if start < 0 or end < 0:
        return None
    kind = content[start + len("[DIRETA:") : end].strip().casefold()
    return kind if kind in _DIRECT_KINDS else None


def _pre_planner_guardrails(message: str) -> AgentTurnResult | None:
    if not message.strip():
        return AgentTurnResult(
            kind=AgentTurnKind.AI_RESPONSE,
            answer=replies.EMPTY_MESSAGE_REPLY,
            needs_human=False,
            capability=AgentCapabilityKind.AI,
            warnings=["empty_message"],
        )
    if is_explicit_human_request(message):
        return _handoff(["human_requested"])
    return None


def _elapsed_ms(started_ns: int) -> int:
    return max(0, (monotonic_ns() - started_ns) // 1_000_000)


def planner_failure_result(error_code: str | None) -> AgentTurnResult:
    """Fallback final explícito quando o planner falha (emenda E5 da 0009).

    Não chama o modelo principal, não abre agenda e não lê "sim/não" por regex:
    responde uma mensagem fixa que pede para reformular e indica o caminho para
    um atendente que não depende do planner (guardrail `HUMAN_PATTERNS`).
    """
    return AgentTurnResult(
        kind=AgentTurnKind.AI_RESPONSE,
        answer=replies.PLANNER_FAILURE_MESSAGE,
        needs_human=False,
        capability=AgentCapabilityKind.AI,
        warnings=["planner_unavailable", "router_source:fallback", f"router_fallback:{error_code}"],
    )


def _execute_route(
    context: AgentTurnContext, decision: PlannerDecision, *, human_offer_pending: bool
) -> AgentTurnResult:
    route = decision.route
    if route == PlannerRoute.HUMAN:
        return _handoff(["human_requested"])
    if route == PlannerRoute.HUMAN_OFFER_REPLY:
        if not human_offer_pending:
            # Sem oferta pendente, "sim/não" não tem a que responder.
            return _answer(context, decision)
        if decision.human_offer_reply == "accept":
            return _handoff(["human_offer_accepted"])
        if decision.human_offer_reply == "decline":
            return _human_offer_declined()
        return _clarification()
    if route == PlannerRoute.SOCIAL:
        return AgentTurnResult(
            kind=AgentTurnKind.AI_RESPONSE,
            answer=replies.social_reply(decision.social_kind or "greeting", context.agent),
            needs_human=False,
            capability=AgentCapabilityKind.AI,
        )
    if route == PlannerRoute.CLARIFY:
        return _clarification()
    if route == PlannerRoute.SCHEDULING:
        result = AppointmentCapabilityV2().handle(context)
        return result if result is not None else _answer(context, decision)
    if route == PlannerRoute.CATALOG:
        return _answer(context, decision, catalog_query=catalog_query_from_decision(decision))
    return _answer(context, decision)


def _answer(
    context: AgentTurnContext,
    decision: PlannerDecision,
    *,
    catalog_query: catalog_lookup.CatalogLookupQuery | None = None,
) -> AgentTurnResult:
    return _run_ai_turn(
        context,
        retrieval_query=decision.retrieval_query,
        catalog_query=catalog_query,
    )


def catalog_query_from_decision(decision: PlannerDecision) -> catalog_lookup.CatalogLookupQuery:
    """Consulta de catálogo só do payload do planner; a mensagem não é reinterpretada.

    Rota `catalog` sem `catalog_query` vira a consulta neutra da spec 0006 §1
    (sem texto nem filtros: lista por nome, limitada).
    """
    payload = decision.catalog_query
    if payload is None:
        return catalog_lookup.CatalogLookupQuery(text=None)
    return catalog_lookup.CatalogLookupQuery(
        text=payload.text,
        kind=payload.kind,
        category=payload.category,
        max_price=None if payload.max_price is None else Decimal(str(payload.max_price)),
        min_price=None if payload.min_price is None else Decimal(str(payload.min_price)),
        sort=payload.sort or "relevance",
    )


def _run_ai_turn(
    context: AgentTurnContext,
    *,
    retrieval_query: str | None = None,
    catalog_query: catalog_lookup.CatalogLookupQuery | None = None,
) -> AgentTurnResult:
    ai_result = ai_engine.run_for_agent(
        context.db,
        context.company,
        context.agent,
        context.inbound_message.content,
        history=context.history,
        usage_origin=AIUsageOrigin.CONVERSATION,
        conversation_id=context.conversation.id,
        inbound_message_id=context.inbound_message.id,
        retrieval_query=retrieval_query,
        catalog_query=catalog_query,
    )
    return AgentTurnResult(
        kind=(
            AgentTurnKind.WAITING_HUMAN
            if ai_result.needs_human
            else AgentTurnKind.AI_RESPONSE
        ),
        answer=ai_result.answer,
        needs_human=ai_result.needs_human,
        capability=AgentCapabilityKind.AI,
        warnings=ai_result.warnings,
        sources=[source.model_dump(mode="json") for source in ai_result.sources],
        usage_record_id=ai_result.usage_record_id,
        ai_called=True,
    )


def planner_history(history: list[dict[str, str]]) -> list[ChatMessage]:
    """Histórico do pipeline como turnos; mensagens de sistema ficam de fora."""
    return [
        ChatMessage(_HISTORY_ROLES[item["sender"]], item.get("content", ""))
        for item in history
        if item.get("sender") in _HISTORY_ROLES and item.get("content", "").strip()
    ]


def _memory_summary(session) -> str | None:
    if session is None:
        return None
    memory = scheduling_agent_sessions.memory_from_payload(getattr(session, "memory", {}))
    parts = []
    if memory.service_name:
        parts.append(f"serviço: {memory.service_name}")
    if memory.target_date:
        parts.append(f"data: {memory.target_date.strftime('%d/%m')}")
    if memory.preferred_period:
        parts.append(f"período: {memory.preferred_period}")
    if memory.offered_slots:
        parts.append(f"{len(memory.offered_slots)} horários ofertados")
    if memory.selected_slot:
        parts.append("horário escolhido aguardando confirmação")
    return "; ".join(parts) or None


def _handoff(warnings: list[str]) -> AgentTurnResult:
    return AgentTurnResult(
        kind=AgentTurnKind.WAITING_HUMAN,
        answer=replies.HUMAN_HANDOFF_MESSAGE,
        needs_human=True,
        capability=AgentCapabilityKind.AI,
        warnings=warnings,
    )


def _human_offer_declined() -> AgentTurnResult:
    return AgentTurnResult(
        kind=AgentTurnKind.AI_RESPONSE,
        answer=replies.HUMAN_OFFER_DECLINED_MESSAGE,
        needs_human=False,
        capability=AgentCapabilityKind.AI,
        warnings=["human_offer_declined"],
    )


def _clarification() -> AgentTurnResult:
    return AgentTurnResult(
        kind=AgentTurnKind.AI_RESPONSE,
        answer=replies.CLARIFICATION_MESSAGE,
        needs_human=False,
        capability=AgentCapabilityKind.AI,
        warnings=["intent_clarification_required"],
    )


def _with_warnings(result: AgentTurnResult, extra: list[str]) -> AgentTurnResult:
    return replace(result, warnings=[*result.warnings, *extra])
