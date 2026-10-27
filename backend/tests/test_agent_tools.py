"""Ferramentas do agente e seus limites (spec 0009 §1, emenda E6)."""

import json
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.agent_runtime import replies, tools
from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnKind,
    AgentTurnResult,
)
from app.ai.provider import ToolCall
from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind
from app.knowledge.catalog_lookup import CatalogLookupItem

pytestmark = pytest.mark.no_db


def _item(name: str, amount: str, index: int = 0) -> CatalogLookupItem:
    return CatalogLookupItem(
        knowledge_id=uuid4(), knowledge_base_id=uuid4(), kind="service", name=name,
        description="d" * 50, category="Barba", price_mode="fixed",
        price_amount=Decimal(amount), currency="BRL", availability="available",
        notes=None, duration_minutes=30 + index, requires_scheduling=True, sku=None,
        unit=None, score=0.9,
    )


def _source(index: int) -> PlaygroundSource:
    return PlaygroundSource(
        kind=PlaygroundSourceKind.FAQ, source_id=uuid4(), knowledge_base_id=uuid4(),
        knowledge_base_name="Base", title=f"FAQ {index}", excerpt="x" * 900, score=0.8,
    )


@pytest.fixture
def session(monkeypatch):
    lookups: list = []
    searches: list = []
    scheduling: list = []

    def fake_lookup(_db, _company, _agent, query):
        lookups.append(query)
        return [_item(f"Serviço {index}", f"{30 + index}.00", index) for index in range(15)]

    def fake_search(_db, _company, _agent, query, *, limit):
        searches.append((query, limit))
        return SimpleNamespace(sources=[_source(index) for index in range(8)], warnings=[])

    class FakeV2:
        def handle(self, context):
            scheduling.append(context.planner.scheduling_signal)
            if context.planner.scheduling_signal.operation == "info":
                return None
            return AgentTurnResult(
                kind=AgentTurnKind.APPOINTMENT_RESPONSE, answer="Qual dia?",
                needs_human=False, capability=AgentCapabilityKind.APPOINTMENT,
            )

    monkeypatch.setattr(tools.catalog_lookup, "lookup", fake_lookup)
    monkeypatch.setattr(tools.retrieval, "search_knowledge", fake_search)
    monkeypatch.setattr(tools, "AppointmentCapabilityV2", FakeV2)
    context = SimpleNamespace(
        db=None, company=SimpleNamespace(id=uuid4()), agent=SimpleNamespace(name="Bia"),
        inbound_message=SimpleNamespace(content="quanto custa?"), planner=None,
    )
    toolbox = tools.ToolSession(context, human_offer_pending=True)
    toolbox.calls = SimpleNamespace(lookups=lookups, searches=searches, scheduling=scheduling)
    return toolbox


def test_tool_schemas_are_valid_and_named() -> None:
    schemas = tools.tool_schemas()

    names = [schema["function"]["name"] for schema in schemas]
    assert names == [
        "search_knowledge", "lookup_catalog", "open_scheduling", "request_human",
        "reply_human_offer",
    ]
    for schema in schemas:
        assert schema["type"] == "function"
        parameters = schema["function"]["parameters"]
        assert parameters["type"] == "object"
        assert parameters["additionalProperties"] is False
        assert "$ref" not in json.dumps(parameters)
        assert schema["function"]["description"]
    assert tools.TERMINAL_TOOLS == {"request_human", "open_scheduling", "reply_human_offer"}


def test_execute_lookup_catalog_returns_items_limited(session) -> None:
    [result] = session.execute([ToolCall("lookup_catalog", {"text": "barba",
                                                            "sort": "price_asc"})])

    assert result.error is None and result.terminal is False
    payload = json.loads(result.content)
    assert session.calls.lookups[0].sort == "price_asc"
    assert session.calls.lookups[0].limit == tools.MAX_CATALOG_ITEMS
    assert len(payload["items"]) <= tools.MAX_CATALOG_ITEMS
    assert payload["items"][0]["price_amount"] == "30.00"
    assert "knowledge_id" not in payload["items"][0]
    assert len(result.content) <= tools.MAX_RESULT_CHARACTERS
    assert [source.kind.value for source in session.sources][:1] == ["service"]


def test_search_knowledge_result_is_truncated_to_budget(session) -> None:
    [result] = session.execute([ToolCall("search_knowledge", {"query": "estacionamento"})])

    payload = json.loads(result.content)
    assert session.calls.searches == [("estacionamento", tools.MAX_KNOWLEDGE_SOURCES)]
    assert len(result.content) <= tools.MAX_RESULT_CHARACTERS
    assert payload["truncated"] is True
    assert 0 < len(payload["sources"]) <= tools.MAX_KNOWLEDGE_SOURCES


def test_execute_open_scheduling_and_request_human_end_turn(session) -> None:
    [scheduling] = session.execute(
        [ToolCall("open_scheduling", {"operation": "create", "date_text": "amanhã"})]
    )
    assert scheduling.terminal is True
    assert scheduling.outcome.answer == "Qual dia?"
    assert session.calls.scheduling[0].date_text == "amanhã"

    other = tools.ToolSession(session.context, human_offer_pending=False)
    [human] = other.execute([ToolCall("request_human", {"reason": "pediu pessoa"})])
    assert human.terminal is True
    assert human.outcome.kind == AgentTurnKind.WAITING_HUMAN
    assert human.outcome.answer == replies.HUMAN_HANDOFF_MESSAGE


def test_open_scheduling_info_is_not_terminal(session) -> None:
    [result] = session.execute([ToolCall("open_scheduling", {"operation": "info"})])

    assert result.terminal is False
    assert json.loads(result.content)["sources"]
    assert session.calls.searches


def test_terminal_precedence_runs_single_effect(session) -> None:
    results = session.execute(
        [
            ToolCall("lookup_catalog", {"text": "barba"}),
            ToolCall("open_scheduling", {"operation": "create"}),
            ToolCall("request_human", {"reason": "a"}),
            ToolCall("request_human", {"reason": "b"}),
        ]
    )

    terminal = [result for result in results if result.terminal]
    assert [result.name for result in terminal] == ["request_human"]
    assert terminal[0].outcome.answer == replies.HUMAN_HANDOFF_MESSAGE
    # Nada mais roda depois da ação terminal escolhida.
    assert session.calls.scheduling == []
    assert session.calls.lookups == []
    assert [result.error for result in results] == [
        "skipped_after_terminal", "skipped_after_terminal", None, "too_many_tool_calls"
    ]


def test_scheduling_and_accept_offer_prefers_human_and_never_opens_twice(session) -> None:
    results = session.execute(
        [
            ToolCall("open_scheduling", {"operation": "create"}),
            ToolCall("open_scheduling", {"operation": "create"}),
            ToolCall("reply_human_offer", {"reply": "accept"}),
        ]
    )

    [terminal] = [result for result in results if result.terminal]
    assert terminal.name == "reply_human_offer"
    assert terminal.outcome.warnings == ["human_offer_accepted"]
    assert session.calls.scheduling == []

    again = tools.ToolSession(session.context, human_offer_pending=False)
    results = again.execute(
        [ToolCall("open_scheduling", {"operation": "create"}),
         ToolCall("open_scheduling", {"operation": "create"})]
    )
    assert [result.terminal for result in results] == [True, False]
    assert len(session.calls.scheduling) == 1


def test_reply_human_offer_decline_and_without_pending_offer(session) -> None:
    [declined] = session.execute([ToolCall("reply_human_offer", {"reply": "decline"})])
    assert declined.terminal is True
    assert declined.outcome.answer == replies.HUMAN_OFFER_DECLINED_MESSAGE

    without = tools.ToolSession(session.context, human_offer_pending=False)
    [result] = without.execute([ToolCall("reply_human_offer", {"reply": "accept"})])
    assert result.terminal is False and result.error == "no_pending_offer"


def test_invalid_arguments_unknown_tool_and_internal_error(session, monkeypatch) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("banco caiu")

    results = session.execute(
        [
            ToolCall("lookup_catalog", {"sort": "aleatorio"}),
            ToolCall("delete_everything", {}),
            ToolCall("search_knowledge", {"query": "x", "extra": 1}),
        ]
    )
    assert [result.error for result in results] == [
        "invalid_arguments", "unknown_tool", "invalid_arguments"
    ]
    assert all(result.terminal is False for result in results)
    assert all(json.loads(result.content)["error"] for result in results)

    monkeypatch.setattr(tools.catalog_lookup, "lookup", boom)
    [failed] = session.execute([ToolCall("lookup_catalog", {"text": "corte"})])
    assert failed.error == "tool_error"
    assert "banco caiu" not in failed.content


def test_repeated_call_is_idempotent_and_calls_per_round_are_limited(session) -> None:
    session.execute([ToolCall("lookup_catalog", {"text": "barba"})])
    [again] = session.execute([ToolCall("lookup_catalog", {"text": "barba"})])
    assert len(session.calls.lookups) == 1
    assert again.cached is True

    many = [ToolCall("search_knowledge", {"query": f"q{index}"}) for index in range(6)]
    results = session.execute(many)
    executed = [result for result in results if result.error is None]
    assert len(executed) == tools.MAX_TOOL_CALLS_PER_ROUND
    assert [result.error for result in results][tools.MAX_TOOL_CALLS_PER_ROUND:] == [
        "too_many_tool_calls"
    ] * (6 - tools.MAX_TOOL_CALLS_PER_ROUND)
