"""Ferramentas do modelo principal no modo `AGENT_ROUTER=tools` (spec 0009).

Cada ferramenta tem schema Pydantic (`extra=forbid`) e é executada pelos
mesmos caminhos do executor da 0008 (busca, catálogo, agenda V2, handoff).

Guardrails (emenda E6):
- no máximo `MAX_TOOL_CALLS_PER_ROUND` chamadas por rodada; o excesso é
  recusado (`too_many_tool_calls`);
- itens e fontes limitados e resultado enviado de volta ao modelo com até
  `MAX_RESULT_CHARACTERS` (JSON válido com `truncated`);
- argumentos inválidos, ferramenta inexistente e erro interno viram resultado
  de erro, nunca exceção;
- a mesma chamada (nome + argumentos) no mesmo turno reaproveita o resultado;
- `request_human`, `open_scheduling` e `reply_human_offer` são terminais: só
  uma ação terminal roda por turno, pela precedência `request_human` >
  `reply_human_offer(accept)` > `open_scheduling` > `reply_human_offer(decline)`,
  e nenhuma outra chamada do lote é executada depois dela.
"""

import copy
import dataclasses
import json
import logging
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent_runtime import replies
from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.planner import PlannerDecision, PlannerRoute, SchedulingSignal
from app.agent_runtime.scheduling import AppointmentCapabilityV2
from app.ai import retrieval
from app.ai.context_builder import catalog_item_payload
from app.ai.provider import ToolCall
from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind
from app.knowledge import catalog_lookup
from app.knowledge.pricing import format_price

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS_PER_ROUND = 3
MAX_CATALOG_ITEMS = 10
MAX_KNOWLEDGE_SOURCES = 5
MAX_RESULT_CHARACTERS = 4000


class SearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=300)


class LookupCatalogArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=200)
    kind: Literal["product", "service"] | None = None
    category: str | None = Field(default=None, max_length=255)
    max_price: float | None = Field(default=None, ge=0)
    min_price: float | None = Field(default=None, ge=0)
    sort: Literal["relevance", "price_asc", "price_desc"] | None = None


class RequestHumanArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=200)


class ReplyHumanOfferArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reply: Literal["accept", "decline"]


_TOOLS: dict[str, tuple[type[BaseModel], str]] = {
    "search_knowledge": (
        SearchKnowledgeArgs,
        "Busca na base de conhecimento da empresa (políticas, FAQ, perfil, documentos).",
    ),
    "lookup_catalog": (
        LookupCatalogArgs,
        "Consulta produtos e serviços com preço, duração e disponibilidade da tabela. "
        'sort aceita só "relevance", "price_asc" (mais barato) ou "price_desc" (mais caro); '
        'kind aceita só "product" ou "service".',
    ),
    "open_scheduling": (
        SchedulingSignal,
        "Passa a conversa para a agenda assim que o cliente quiser marcar, consultar ou "
        "cancelar um horário, mesmo sem serviço ou data (a agenda pergunta o que faltar). "
        'operation aceita só "create" (marcar), "status" (saber se o horário está '
        'confirmado), "cancel" (cancelar) ou "info" (como funciona o agendamento). '
        "Copie em service_text, date_text, period e time_text os trechos ditos. "
        "Encerra o turno.",
    ),
    "request_human": (
        RequestHumanArgs,
        "Chama um atendente humano quando o cliente pede uma pessoa. Encerra o turno.",
    ),
    "reply_human_offer": (
        ReplyHumanOfferArgs,
        "Registra a resposta do cliente a uma oferta pendente de atendimento humano. "
        'reply aceita só "accept" (aceitou) ou "decline" (recusou). Encerra o turno.',
    ),
}
TERMINAL_TOOLS = {"request_human", "open_scheduling", "reply_human_offer"}
_TERMINAL_PRIORITY = {
    ("request_human", None): 0,
    ("reply_human_offer", "accept"): 1,
    ("open_scheduling", None): 2,
    ("reply_human_offer", "decline"): 3,
}


def tool_schemas() -> list[dict[str, Any]]:
    """Ferramentas no formato do Ollama (`type=function`), sem `$ref`."""
    from app.agent_runtime.planner import _inline_refs

    schemas = []
    for name, (model, description) in _TOOLS.items():
        parameters = model.model_json_schema()
        parameters = _inline_refs(parameters, parameters.pop("$defs", {}))
        schemas.append(
            {
                "type": "function",
                "function": {"name": name, "description": description, "parameters": parameters},
            }
        )
    return schemas


@dataclass(frozen=True)
class ToolResult:
    name: str
    content: str
    terminal: bool = False
    outcome: AgentTurnResult | None = None
    error: str | None = None
    cached: bool = False


@dataclass
class ToolSession:
    """Estado das ferramentas de um turno: cache, fontes e ação terminal."""

    context: Any
    human_offer_pending: bool
    sources: list[PlaygroundSource] = field(default_factory=list)
    terminal_result: ToolResult | None = None
    _cache: dict[str, ToolResult] = field(default_factory=dict)

    def execute(self, calls: list[ToolCall]) -> list[ToolResult]:
        """Executa um lote (uma rodada), respeitando limite, precedência e cache."""
        results: list[ToolResult | None] = [None] * len(calls)
        accepted = list(range(min(len(calls), MAX_TOOL_CALLS_PER_ROUND)))
        for index in range(MAX_TOOL_CALLS_PER_ROUND, len(calls)):
            results[index] = _error(calls[index].name, "too_many_tool_calls")

        parsed: dict[int, BaseModel] = {}
        for index in accepted:
            call = calls[index]
            spec = _TOOLS.get(call.name)
            if spec is None:
                results[index] = _error(call.name, "unknown_tool")
                continue
            try:
                parsed[index] = spec[0].model_validate(call.arguments)
            except ValidationError:
                results[index] = _error(call.name, "invalid_arguments")

        terminal_index = self._choose_terminal(calls, parsed)
        if self.terminal_result is not None or terminal_index is not None:
            for index in parsed:
                if index != terminal_index:
                    results[index] = _error(calls[index].name, "skipped_after_terminal")
            if terminal_index is not None and self.terminal_result is None:
                results[terminal_index] = self._run(calls[terminal_index], parsed[terminal_index])
            elif terminal_index is not None:
                results[terminal_index] = _error(
                    calls[terminal_index].name, "skipped_after_terminal"
                )
            return [result for result in results if result is not None]

        for index, args in parsed.items():
            results[index] = self._run(calls[index], args)
        return [result for result in results if result is not None]

    def _choose_terminal(self, calls: list[ToolCall], parsed: dict[int, BaseModel]) -> int | None:
        candidates = []
        for index, args in parsed.items():
            name = calls[index].name
            if name not in TERMINAL_TOOLS:
                continue
            if name == "open_scheduling" and args.operation == "info":
                continue
            if name == "reply_human_offer" and not self.human_offer_pending:
                continue
            key = (name, args.reply if name == "reply_human_offer" else None)
            candidates.append((_TERMINAL_PRIORITY[key], index))
        return min(candidates)[1] if candidates else None

    def _run(self, call: ToolCall, args: BaseModel) -> ToolResult:
        cache_key = f"{call.name}:{args.model_dump_json()}"
        if cache_key in self._cache:
            return replace(self._cache[cache_key], cached=True)
        try:
            result = getattr(self, f"_tool_{call.name}")(args)
        except Exception:  # noqa: BLE001 - erro da ferramenta não derruba o turno
            logger.exception("Falha na ferramenta %s", call.name)
            result = _error(call.name, "tool_error")
        if result.terminal:
            self.terminal_result = result
        self._cache[cache_key] = result
        return result

    def _tool_search_knowledge(self, args: SearchKnowledgeArgs) -> ToolResult:
        found = retrieval.search_knowledge(
            self.context.db,
            self.context.company,
            self.context.agent,
            args.query,
            limit=MAX_KNOWLEDGE_SOURCES,
        )
        sources = found.sources[:MAX_KNOWLEDGE_SOURCES]
        self.sources.extend(sources)
        rows = [
            {"kind": source.kind.value, "title": source.title, "content": source.excerpt}
            for source in sources
        ]
        return ToolResult("search_knowledge", _fit("sources", rows))

    def _tool_lookup_catalog(self, args: LookupCatalogArgs) -> ToolResult:
        items = catalog_lookup.lookup(
            self.context.db,
            self.context.company,
            self.context.agent,
            catalog_lookup.CatalogLookupQuery(
                text=args.text,
                kind=args.kind,
                category=args.category,
                max_price=None if args.max_price is None else Decimal(str(args.max_price)),
                min_price=None if args.min_price is None else Decimal(str(args.min_price)),
                sort=args.sort or "relevance",
                limit=MAX_CATALOG_ITEMS,
            ),
        )[:MAX_CATALOG_ITEMS]
        self.sources.extend(_catalog_source(item) for item in items)
        return ToolResult("lookup_catalog", _fit("items", [catalog_item_payload(i) for i in items]))

    def _tool_open_scheduling(self, args: SchedulingSignal) -> ToolResult:
        if args.operation == "info":
            return replace(
                self._tool_search_knowledge(
                    SearchKnowledgeArgs(query=self.context.inbound_message.content[:300])
                ),
                name="open_scheduling",
            )
        decision = PlannerDecision(
            route=PlannerRoute.SCHEDULING, confidence=1.0, scheduling_signal=args
        )
        outcome = AppointmentCapabilityV2().handle(_with_planner(self.context, decision))
        if outcome is None:
            return _error("open_scheduling", "scheduling_unavailable")
        return ToolResult("open_scheduling", '{"status": "scheduling"}', True, outcome)

    def _tool_request_human(self, _args: RequestHumanArgs) -> ToolResult:
        return ToolResult(
            "request_human", '{"status": "handoff"}', True, handoff(["human_requested"])
        )

    def _tool_reply_human_offer(self, args: ReplyHumanOfferArgs) -> ToolResult:
        if not self.human_offer_pending:
            return _error("reply_human_offer", "no_pending_offer")
        if args.reply == "accept":
            return ToolResult(
                "reply_human_offer",
                '{"status": "handoff"}',
                True,
                handoff(["human_offer_accepted"]),
            )
        return ToolResult(
            "reply_human_offer",
            '{"status": "declined"}',
            True,
            AgentTurnResult(
                kind=AgentTurnKind.AI_RESPONSE,
                answer=replies.HUMAN_OFFER_DECLINED_MESSAGE,
                needs_human=False,
                capability=AgentCapabilityKind.AI,
                warnings=["human_offer_declined"],
            ),
        )


def handoff(warnings: list[str]) -> AgentTurnResult:
    return AgentTurnResult(
        kind=AgentTurnKind.WAITING_HUMAN,
        answer=replies.HUMAN_HANDOFF_MESSAGE,
        needs_human=True,
        capability=AgentCapabilityKind.AI,
        warnings=warnings,
    )


def _error(name: str, code: str) -> ToolResult:
    return ToolResult(name, json.dumps({"error": code}), error=code)


def _fit(key: str, rows: list[dict[str, Any]]) -> str:
    """JSON válido com o máximo de linhas que cabe em MAX_RESULT_CHARACTERS."""
    truncated = False
    text_limit: int | None = None
    while True:
        shown = [
            {
                name: (value[:text_limit] if text_limit and isinstance(value, str) else value)
                for name, value in row.items()
            }
            for row in rows
        ]
        content = json.dumps({key: shown, "truncated": truncated}, ensure_ascii=False)
        if len(content) <= MAX_RESULT_CHARACTERS:
            return content
        truncated = True
        if len(rows) > 1:
            rows = rows[:-1]
        elif text_limit is None or text_limit > 50:
            # Uma linha só e ainda grande: encurta os textos dela.
            text_limit = 500 if text_limit is None else text_limit // 2
        else:
            return json.dumps({key: [], "truncated": True})


def _with_planner(context: Any, decision: PlannerDecision) -> Any:
    if dataclasses.is_dataclass(context):
        return replace(context, planner=decision)
    clone = copy.copy(context)
    clone.planner = decision
    return clone


def _catalog_source(item: catalog_lookup.CatalogLookupItem) -> PlaygroundSource:
    excerpt = f"{item.name}: {format_price(item.price_mode, item.price_amount, item.currency)}"
    if item.kind == "service" and item.duration_minutes:
        excerpt += f" · {item.duration_minutes} min"
    return PlaygroundSource(
        kind=PlaygroundSourceKind(item.kind),
        source_id=item.knowledge_id,
        knowledge_base_id=item.knowledge_base_id,
        knowledge_base_name="Catálogo",
        title=item.name,
        excerpt=excerpt,
        score=item.score,
    )
