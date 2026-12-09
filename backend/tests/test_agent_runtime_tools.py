"""Modo AGENT_ROUTER=tools: planejar e responder na chamada principal (spec 0009)."""

import json
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.agent_runtime import planner as planner_module
from app.agent_runtime import replies, tools
from app.agent_runtime import scheduling as runtime_scheduling
from app.agents.models import Agent
from app.ai import engine as ai_engine
from app.ai.models import AIUsageRecord
from app.ai.provider import (
    AICompletion,
    AICompletionUsage,
    AIProviderError,
    AIProviderToolsUnsupportedError,
    ToolCall,
)
from app.ai.retrieval import KnowledgeEvidence
from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind
from app.ai.validator import HUMAN_OFFER_FALLBACK
from app.conversations.pipeline import ProcessingAction, process_inbound_message
from app.core.config import get_settings
from app.knowledge.models import KnowledgeBase
from app.scheduling.agent_v2.core import SchedulingAgentDecision
from app.scheduling.agent_v2.types import (
    SchedulingAgentAction,
    SchedulingAgentSessionState,
    SchedulingAgentTurn,
)
from tests.test_conversation_pipeline import _auth, _inbound, _setup


class ScriptedProvider:
    """Devolve, em ordem, as respostas roteirizadas (texto ou tool_calls)."""

    def __init__(self, *steps) -> None:
        self.steps = list(steps)
        self.calls: list[dict] = []

    def chat(self, messages, *, response_format=None, tools=None):
        self.calls.append({"messages": list(messages), "tools": tools})
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        if isinstance(step, list):
            return AICompletion(content="", provider="fake", model="main",
                                usage=AICompletionUsage(), tool_calls=step)
        return AICompletion(content=step, provider="fake", model="main",
                            usage=AICompletionUsage())


@pytest.fixture
def tools_mode(monkeypatch):
    def install(provider: ScriptedProvider, *, rounds: int = 2) -> ScriptedProvider:
        settings = get_settings()
        monkeypatch.setattr(settings, "agent_router", "tools")
        monkeypatch.setattr(settings, "agent_router_max_tool_rounds", rounds)
        monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
        return provider

    return install


def _add_service(client, db_session, token, name="Corte clássico", amount="45.00"):
    base = db_session.scalar(select(KnowledgeBase).where(KnowledgeBase.name == "Geral"))
    assert client.post(
        f"/api/v1/knowledge/bases/{base.id}/services",
        json={"name": name, "price_mode": "fixed", "price_amount": amount, "currency": "BRL",
              "availability": "available", "duration_minutes": 30,
              "requires_scheduling": True},
        headers=_auth(token),
    ).status_code == 201


def test_tools_mode_price_question_two_calls(client, db_session, tools_mode):
    token, company, channel, _agent = _setup(client, db_session)
    _add_service(client, db_session, token)
    provider = tools_mode(ScriptedProvider(
        [ToolCall("lookup_catalog", {"text": "corte clássico"})],
        "O Corte clássico custa R$ 45,00 e leva 30 minutos.",
    ))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "quanto é o corte clássico?")
    )

    assert len(provider.calls) == 2
    assert {tool["function"]["name"] for tool in provider.calls[0]["tools"]} >= {
        "lookup_catalog", "request_human"
    }
    tool_message = provider.calls[1]["messages"][-1]
    assert tool_message.role == "tool" and tool_message.tool_name == "lookup_catalog"
    assert '"price_amount": "45.00"' in tool_message.content
    assert provider.calls[1]["messages"][-2].tool_calls[0].name == "lookup_catalog"
    assert result.outbound_message.content == "O Corte clássico custa R$ 45,00 e leva 30 minutos."
    assert result.outbound_message.ai_sources[0]["title"] == "Corte clássico"
    assert "router_source:tools" in result.outbound_message.warning_codes
    assert "tool:lookup_catalog" in result.outbound_message.warning_codes
    assert len(db_session.scalars(select(AIUsageRecord)).all()) == 2


def test_tools_mode_open_scheduling_hands_to_v2_same_turn(
    client, db_session, tools_mode, monkeypatch
):
    token, company, channel, agent_data = _setup(client, db_session)
    agent = db_session.get(Agent, agent_data["id"])
    agent.appointments_enabled = True
    db_session.commit()
    _add_service(client, db_session, token, "Corte de cabelo")
    specialist = []
    monkeypatch.setattr(
        runtime_scheduling,
        "start_or_continue_scheduling_v2",
        lambda data: specialist.append(data) or SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer="Para qual dia você quer o corte?",
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.ASK_USER,
            ),
            system_prompt="s", host_contract="h",
        ),
    )
    provider = tools_mode(ScriptedProvider(
        [ToolCall("open_scheduling", {"operation": "create", "service_text": "corte"})],
        "não deveria ser chamado",
    ))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "quero cortar")
    )

    assert len(provider.calls) == 1
    assert result.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert result.outbound_message.content == "Para qual dia você quer o corte?"
    assert specialist[0].memory.service_name == "Corte de cabelo"
    assert "tool:open_scheduling" in result.outbound_message.warning_codes


def test_tools_mode_request_human_ends_turn_without_new_call(client, db_session, tools_mode):
    _token, company, channel, _agent = _setup(client, db_session)
    provider = tools_mode(ScriptedProvider(
        [ToolCall("request_human", {"reason": "pediu"}),
         ToolCall("lookup_catalog", {"text": "x"})],
        "não deveria ser chamado",
    ))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "me passa pra alguém daí")
    )

    assert len(provider.calls) == 1
    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message.needs_human is True


@pytest.mark.parametrize("kind", ["greeting", "thanks"])
def test_tools_mode_direct_social_answer_without_tools_is_valid(
    client, db_session, tools_mode, kind
):
    """Turno sem ferramenta é resposta direta válida (CA-4), com texto fixo do tipo."""
    _token, company, channel, agent_data = _setup(client, db_session)
    agent = db_session.get(Agent, agent_data["id"])
    provider = tools_mode(ScriptedProvider(f"[DIRETA:{kind}] Olá! Como posso ajudar?"))

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "eae"))

    assert len(provider.calls) == 1
    assert result.outbound_message.content == replies.social_reply(kind, agent)
    assert result.outbound_message.needs_human is False
    codes = result.outbound_message.warning_codes
    assert f"tools_direct:{kind}" in codes
    assert not any(code.startswith("router_fallback") for code in codes)
    assert "human_offer_pending" not in codes


def test_tools_mode_direct_marker_at_the_end_is_accepted(client, db_session, tools_mode):
    """O gpt-oss às vezes põe a etiqueta no fim; o texto do modelo é descartado igual."""
    _token, company, channel, agent_data = _setup(client, db_session)
    agent = db_session.get(Agent, agent_data["id"])
    tools_mode(ScriptedProvider("De nada! 😊 [DIRETA:thanks]"))

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "valeu"))

    assert result.outbound_message.content == replies.social_reply("thanks", agent)
    assert "tools_direct:thanks" in result.outbound_message.warning_codes


def test_tools_mode_ambiguous_direct_answer_uses_fixed_clarification(
    client, db_session, tools_mode
):
    _token, company, channel, _agent = _setup(client, db_session)
    tools_mode(ScriptedProvider("[DIRETA:clarify] Você quer marcar ou saber o horário?"))

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "horário"))

    assert result.outbound_message.content == replies.CLARIFICATION_MESSAGE
    assert "intent_clarification_required" in result.outbound_message.warning_codes


@pytest.mark.parametrize(
    "answer",
    [
        "O corte custa R$ 999,00.",
        "Ficamos na Rua das Flores, 123, e aceitamos Pix e cartão.",
    ],
    ids=["invented_price", "institutional_fact"],
)
def test_tools_mode_factual_answer_without_evidence_is_rejected(
    client, db_session, tools_mode, answer
):
    """R2-F2: sem ferramenta não há evidência; o fato do modelo não chega ao cliente."""
    _token, company, channel, _agent = _setup(client, db_session)
    tools_mode(ScriptedProvider(answer))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "quanto é o corte e onde fica?")
    )

    assert result.outbound_message.content == HUMAN_OFFER_FALLBACK
    assert "999" not in result.outbound_message.content
    assert result.outbound_message.ai_sources == []
    codes = result.outbound_message.warning_codes
    assert {"tools_no_evidence", "human_offer_pending"} <= set(codes)


def test_tools_mode_social_marker_never_carries_model_facts(client, db_session, tools_mode):
    _token, company, channel, agent_data = _setup(client, db_session)
    agent = db_session.get(Agent, agent_data["id"])
    tools_mode(ScriptedProvider("[DIRETA:greeting] Oi! O corte custa R$ 999,00."))

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "oi"))

    assert result.outbound_message.content == replies.social_reply("greeting", agent)
    assert "999" not in result.outbound_message.content


def test_tools_mode_search_knowledge_with_sources_answers(
    client, db_session, tools_mode, monkeypatch
):
    _token, company, channel, _agent = _setup(client, db_session)
    source = PlaygroundSource(
        kind=PlaygroundSourceKind.FAQ, source_id=uuid4(), knowledge_base_id=uuid4(),
        knowledge_base_name="Geral", title="Pagamento", excerpt="Aceitamos Pix.", score=0.9,
    )
    monkeypatch.setattr(
        tools.retrieval, "search_knowledge",
        lambda *_args, **_kwargs: KnowledgeEvidence(sources=[source], warnings=[]),
    )
    provider = tools_mode(ScriptedProvider(
        [ToolCall("search_knowledge", {"query": "formas de pagamento"})],
        "Aceitamos Pix.",
    ))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "aceitam pix?")
    )

    assert len(provider.calls) == 2
    assert result.outbound_message.content == "Aceitamos Pix."
    assert result.outbound_message.ai_sources[0]["title"] == "Pagamento"
    assert "tools_no_evidence" not in result.outbound_message.warning_codes


@pytest.mark.parametrize(
    "answer",
    [
        "Ficamos na Rua das Flores, 123.",
        "O corte custa R$ 999,00.",
        "Aceitamos Pix. Ficamos na Rua das Flores, 123.",
    ],
    ids=["invented_address", "invented_price", "mixed_fact"],
)
def test_tools_mode_pix_source_does_not_authorize_unrelated_facts(
    client, db_session, tools_mode, monkeypatch, answer
):
    _token, company, channel, _agent = _setup(client, db_session)
    source = PlaygroundSource(
        kind=PlaygroundSourceKind.FAQ, source_id=uuid4(), knowledge_base_id=uuid4(),
        knowledge_base_name="Geral", title="Pagamento", excerpt="Aceitamos Pix.", score=0.9,
    )
    monkeypatch.setattr(
        tools.retrieval, "search_knowledge",
        lambda *_args, **_kwargs: KnowledgeEvidence(sources=[source], warnings=[]),
    )
    provider = tools_mode(ScriptedProvider(
        [ToolCall("search_knowledge", {"query": "formas de pagamento"})], answer,
    ))

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "aceitam Pix? Onde fica?")
    )

    assert len(provider.calls) == 2
    assert result.outbound_message.content == HUMAN_OFFER_FALLBACK
    assert "tools_unsupported_claim" in result.outbound_message.warning_codes
    assert "human_offer_pending" in result.outbound_message.warning_codes


@pytest.mark.parametrize(
    ("call", "answer"),
    [
        (ToolCall("search_knowledge", {"query": "endereço"}), "Ficamos na Rua das Flores, 123."),
        (ToolCall("lookup_catalog", {"text": "corte"}), "O corte custa R$ 999,00."),
    ],
    ids=["search_knowledge", "lookup_catalog"],
)
def test_tools_mode_tool_without_results_does_not_fake_evidence(
    client, db_session, tools_mode, monkeypatch, call, answer
):
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(
        tools.retrieval, "search_knowledge",
        lambda *_args, **_kwargs: KnowledgeEvidence(sources=[], warnings=[]),
    )
    provider = tools_mode(ScriptedProvider([call], answer))

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "e aí?"))

    assert len(provider.calls) == 2
    assert result.outbound_message.content == HUMAN_OFFER_FALLBACK
    assert f"tool:{call.name}" in result.outbound_message.warning_codes
    assert "tools_no_evidence" in result.outbound_message.warning_codes


def test_tools_mode_respects_max_rounds(client, db_session, tools_mode):
    _token, company, channel, _agent = _setup(client, db_session)
    provider = tools_mode(
        ScriptedProvider(
            [ToolCall("search_knowledge", {"query": "a"})],
            [ToolCall("search_knowledge", {"query": "b"})],
            [ToolCall("search_knowledge", {"query": "c"})],
        ),
        rounds=2,
    )

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês abrem na sexta-feira?")
    )

    assert len(provider.calls) == 3
    tool_messages = [m for m in provider.calls[-1]["messages"] if m.role == "tool"]
    assert len(tool_messages) == 2
    assert "tool_rounds_exhausted" in result.outbound_message.warning_codes
    assert "quer que eu chame um atendente humano" in result.outbound_message.content.casefold()


def test_tools_unsupported_falls_back_to_llm_with_warning(
    client, db_session, tools_mode, monkeypatch
):
    _token, company, channel, _agent = _setup(client, db_session)
    tools_mode(ScriptedProvider(AIProviderToolsUnsupportedError("sem tools")))
    planner_calls = []

    class Router:
        def chat(self, messages, *, response_format=None):
            planner_calls.append(messages)
            return AICompletion(
                content=json.dumps({"route": "social", "confidence": 0.9,
                                    "social_kind": "greeting"}),
                provider="fake", model="router", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: Router())

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "eae"))

    assert len(planner_calls) == 1
    assert result.outbound_message.content.startswith("Olá! Tudo bem?")
    assert result.outbound_message.warning_codes == [
        "router:social", "router_source:llm", "router_fallback:tools_unsupported"
    ]


def test_tools_mode_provider_error_also_falls_back_to_llm(
    client, db_session, tools_mode, monkeypatch
):
    _token, company, channel, _agent = _setup(client, db_session)
    tools_mode(ScriptedProvider(AIProviderError("HTTP 500")))

    class Router:
        def chat(self, messages, *, response_format=None):
            return AICompletion(
                content=json.dumps({"route": "clarify", "confidence": 0.9}),
                provider="fake", model="router", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: Router())

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "hm"))

    assert result.outbound_message.content.startswith("Só para eu não entender errado")
    assert "router_fallback:provider_error" in result.outbound_message.warning_codes
