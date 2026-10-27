"""Planner do roteador por inferência (spec 0008).

Uma chamada com saída JSON validada decide a rota do turno vendo histórico e
estado. O planner não responde ao cliente: execução e guardrails ficam no
runtime. Qualquer falha devolve `source="fallback"` com um código auditável.
"""

import json
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from enum import StrEnum
from time import monotonic_ns
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.ai import usage
from app.ai.models import AIUsageOrigin
from app.ai.provider import AIProvider, AIProviderError, ChatMessage, build_router_provider
from app.core.config import Settings, get_settings

# Versão do texto fixo do prompt; mudar o texto exige mudar a versão.
PLANNER_PROMPT_VERSION = "2026-10-27.1"
_CATALOG_HINT_LIMIT = 15


class PlannerRoute(StrEnum):
    ANSWER = "answer"
    CATALOG = "catalog"
    SCHEDULING = "scheduling"
    HUMAN = "human"
    CLARIFY = "clarify"
    SOCIAL = "social"
    HUMAN_OFFER_REPLY = "human_offer_reply"


class CatalogQueryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=200)
    kind: Literal["product", "service"] | None = None
    category: str | None = Field(default=None, max_length=255)
    max_price: float | None = Field(default=None, ge=0)
    min_price: float | None = Field(default=None, ge=0)
    sort: Literal["relevance", "price_asc", "price_desc"] | None = None


class SchedulingSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: Literal["create", "status", "cancel", "info"]
    service_text: str | None = Field(default=None, max_length=200)
    date_text: str | None = Field(default=None, max_length=100)
    period: str | None = Field(default=None, max_length=40)
    time_text: str | None = Field(default=None, max_length=40)


class PlannerDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route: PlannerRoute
    confidence: float = Field(ge=0, le=1)
    needs_retrieval: bool = False
    retrieval_query: str | None = Field(default=None, max_length=300)
    catalog_query: CatalogQueryPayload | None = None
    scheduling_signal: SchedulingSignal | None = None
    human_offer_reply: Literal["accept", "decline"] | None = None
    social_kind: (
        Literal[
            "greeting",
            "thanks",
            "farewell",
            "acknowledgement",
            "identity",
            "clarification_request",
        ]
        | None
    ) = None
    reason: str = Field(default="", max_length=200)


@dataclass(frozen=True)
class PlannerState:
    human_offer_pending: bool
    scheduling_session_state: str | None
    scheduling_memory_summary: str | None


@dataclass(frozen=True)
class PlannerInput:
    message: str
    history: list[ChatMessage]
    state: PlannerState
    business_name: str | None
    catalog_hint: list[str]
    appointments_enabled: bool


@dataclass(frozen=True)
class PlannerUsageContext:
    """Correlação da telemetria (`ai_usage_records.origin=router`)."""

    db: Session
    company_id: uuid.UUID
    agent_id: uuid.UUID
    conversation_id: uuid.UUID | None = None
    inbound_message_id: uuid.UUID | None = None


@dataclass(frozen=True)
class PlannerOutcome:
    decision: PlannerDecision | None
    source: Literal["llm", "fallback"]
    latency_ms: int
    error_code: str | None = None
    # Rota devolvida pelo modelo antes do corte por confiança.
    original_route: PlannerRoute | None = None
    raw: str | None = field(default=None, repr=False)


def planner_response_format() -> dict[str, Any]:
    """JSON schema da decisão, sem `$ref` (os provedores nem sempre os resolvem)."""
    schema = PlannerDecision.model_json_schema()
    definitions = schema.pop("$defs", {})
    return _inline_refs(schema, definitions)


def _inline_refs(node: Any, definitions: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[-1]
            return _inline_refs(deepcopy(definitions[name]), definitions)
        return {key: _inline_refs(value, definitions) for key, value in node.items()}
    if isinstance(node, list):
        return [_inline_refs(item, definitions) for item in node]
    return node


_SYSTEM_PROMPT = """Você é o roteador de mensagens de um Funcionário Virtual de atendimento.
Não responda ao cliente. Devolva somente um JSON no formato pedido, decidindo a
rota da MENSAGEM ATUAL do cliente com base no histórico e no estado.

Rotas:
- answer: dúvida sobre a empresa (endereço, horário de funcionamento,
  pagamento, estacionamento, políticas, quem somos) respondida com conhecimento.
- catalog: pergunta sobre produtos ou serviços, preço, valor, duração,
  disponibilidade de itens ou "o que vocês têm/fazem". Preencha catalog_query
  (text com o item, sort price_asc para "mais barato", price_desc para "mais
  caro", max_price para "até X reais", kind product/service quando dito).
- scheduling: marcar, remarcar, consultar ou cancelar horário, ou perguntar
  como funciona o agendamento. Preencha scheduling_signal.operation:
  create (quer marcar/reservar), status (quer saber se o horário está
  confirmado), cancel (quer cancelar um horário), info (pergunta como funciona,
  se precisa agendar, se é por ordem de chegada). Copie em service_text,
  date_text, period e time_text os trechos ditos pelo cliente.
- human: o cliente pede para falar com uma pessoa/atendente.
- clarify: mensagem ambígua demais para agir (ex.: "Agenda", "Horário?",
  "Tem vaga amanhã?" sem sessão de agenda aberta).
- social: saudação, agradecimento, despedida, "ok"/"legal", pergunta se é robô
  ou pessoa (identity), ou "não entendi" (clarification_request). Preencha
  social_kind.
- human_offer_reply: resposta do cliente a uma oferta pendente de atendimento
  humano. Preencha human_offer_reply com accept ou decline.

Regras:
- Se houver oferta de humano pendente e a mensagem for sim/não ou variações
  ("pode", "pode sim", "quero", "não precisa", "deixa"), use
  human_offer_reply. Se a mensagem trouxer outro assunto, roteie esse assunto.
- Com sessão de agenda aberta, prefira scheduling (escolher horário,
  confirmar com "sim", trocar data ou serviço), salvo mudança clara de assunto.
- Em dúvida entre uma ação e uma pergunta, use clarify.
- Saudação junto de um pedido ("oi, quero marcar") segue o pedido.
- retrieval_query: reescreva a pergunta de forma autocontida quando ela
  depender do histórico ("e o outro?"); senão deixe nulo.
- confidence entre 0 e 1. reason é opcional e curto."""


def build_planner_messages(
    planner_input: PlannerInput, *, history_limit: int | None = None
) -> list[ChatMessage]:
    """System versionado + estado; histórico como turnos; mensagem atual por último."""
    state = planner_input.state
    hint = planner_input.catalog_hint[:_CATALOG_HINT_LIMIT]
    context_lines = [
        f"Empresa: {planner_input.business_name or 'não informada'}",
        f"Catálogo (nomes e categorias): {', '.join(hint) if hint else 'vazio'}",
        f"agendamento habilitado: {'sim' if planner_input.appointments_enabled else 'não'}",
        f"oferta de humano pendente: {'sim' if state.human_offer_pending else 'não'}",
        f"sessão de agenda: {state.scheduling_session_state or 'nenhuma'}",
    ]
    if state.scheduling_memory_summary:
        context_lines.append(f"memória da agenda: {state.scheduling_memory_summary}")
    history = planner_input.history
    if history_limit is not None:
        history = history[-history_limit:] if history_limit > 0 else []
    return [
        ChatMessage("system", f"{_SYSTEM_PROMPT}\n\nESTADO:\n" + "\n".join(context_lines)),
        *history,
        ChatMessage("user", planner_input.message),
    ]


def plan_turn(
    planner_input: PlannerInput,
    *,
    settings: Settings | None = None,
    provider: AIProvider | None = None,
    usage_context: PlannerUsageContext | None = None,
) -> PlannerOutcome:
    """Executa o planner; JSON/schema inválido, timeout ou erro HTTP viram fallback."""
    current = settings or get_settings()
    messages = build_planner_messages(
        planner_input, history_limit=current.agent_router_history_messages
    )
    record = (
        usage.start(
            usage_context.db,
            company_id=usage_context.company_id,
            agent_id=usage_context.agent_id,
            origin=AIUsageOrigin.ROUTER,
            provider=current.agent_router_provider,
            model=current.agent_router_model,
            conversation_id=usage_context.conversation_id,
            inbound_message_id=usage_context.inbound_message_id,
            prompt_characters=sum(len(message.content) for message in messages),
        )
        if usage_context is not None
        else None
    )
    started_ns = monotonic_ns()

    def finish(
        decision: PlannerDecision | None,
        error_code: str | None,
        *,
        completion=None,
        original_route: PlannerRoute | None = None,
        raw: str | None = None,
    ) -> PlannerOutcome:
        latency_ms = max(0, (monotonic_ns() - started_ns) // 1_000_000)
        if record is not None and usage_context is not None:
            if error_code is None and completion is not None:
                usage.succeed(
                    usage_context.db, record, completion, measured_duration_ms=latency_ms
                )
            else:
                usage.fail(
                    usage_context.db,
                    record,
                    failure_code=error_code or "provider_error",
                    measured_duration_ms=latency_ms,
                )
        return PlannerOutcome(
            decision=decision,
            source="llm" if decision is not None else "fallback",
            latency_ms=latency_ms,
            error_code=error_code,
            original_route=original_route,
            raw=raw,
        )

    try:
        chosen = provider or build_router_provider(current)
        completion = chosen.chat(messages, response_format=planner_response_format())
    except AIProviderError as exc:
        return finish(None, "timeout" if _is_timeout(exc) else "provider_error")
    except (ValueError, httpx.HTTPError):
        return finish(None, "provider_error")

    raw = completion.content
    try:
        payload = json.loads(_strip_code_fence(raw))
    except (TypeError, ValueError):
        return finish(None, "invalid_json", raw=raw)
    try:
        decision = PlannerDecision.model_validate(payload)
    except ValidationError:
        return finish(None, "schema_violation", raw=raw)

    original_route = decision.route
    if decision.confidence < current.agent_router_min_confidence:
        decision = decision.model_copy(update={"route": PlannerRoute.CLARIFY})
    return finish(
        decision, None, completion=completion, original_route=original_route, raw=raw
    )


def _is_timeout(exc: BaseException) -> bool:
    cause: BaseException | None = exc
    while cause is not None:
        if isinstance(cause, httpx.TimeoutException | TimeoutError):
            return True
        cause = cause.__cause__ or cause.__context__
    return False


def _strip_code_fence(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    return stripped.strip()
