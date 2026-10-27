"""Runtime com AGENT_ROUTER=llm: guardrails pré, planner e executor (spec 0008 §4)."""

import json

import httpx
import pytest

from app.agent_runtime import planner as planner_module
from app.ai import engine as ai_engine
from app.ai import retrieval
from app.ai.provider import AICompletion, AICompletionUsage, AIProviderError
from app.conversations.pipeline import ProcessingAction, process_inbound_message
from app.core.config import get_settings
from app.knowledge import catalog_lookup
from tests.test_conversation_pipeline import FakeChatProvider, _auth, _inbound, _setup


class FakePlannerProvider:
    """Devolve a decisão configurada para a mensagem (ou a padrão)."""

    def __init__(
        self,
        decisions: dict[str, dict] | None = None,
        default: dict | None = None,
        error: Exception | None = None,
    ) -> None:
        self.decisions = decisions or {}
        self.default = default
        self.error = error
        self.calls: list[list] = []

    def chat(self, messages, *, response_format=None):
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        decision = self.decisions.get(messages[-1].content, self.default)
        return AICompletion(
            content=json.dumps(decision),
            provider="fake",
            model="fake-router",
            usage=AICompletionUsage(),
        )


@pytest.fixture
def llm_router(monkeypatch):
    """Liga AGENT_ROUTER=llm só ao instalar o planner fake."""

    def install(provider: FakePlannerProvider) -> FakePlannerProvider:
        monkeypatch.setattr(get_settings(), "agent_router", "llm")
        monkeypatch.setattr(planner_module, "build_router_provider", lambda _settings: provider)
        return provider

    return install


def _chat(monkeypatch, answer: str | None = None) -> FakeChatProvider:
    provider = FakeChatProvider()
    if answer is not None:
        provider_answer = answer

        def chat(messages, *, response_format=None):
            provider.calls.append(list(messages))
            provider.prompts.append("\n\n".join(m.content for m in messages))
            return AICompletion(
                content=provider_answer,
                provider="fake",
                model="fake-chat",
                usage=AICompletionUsage(),
            )

        provider.chat = chat
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    return provider


def test_explicit_human_request_skips_planner(client, db_session, monkeypatch, llm_router):
    _token, company, channel, _agent = _setup(client, db_session)
    router = llm_router(FakePlannerProvider(default={"route": "answer", "confidence": 1}))
    chat = _chat(monkeypatch)

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Quero falar com atendente")
    )

    assert router.calls == []
    assert chat.calls == []
    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message.content == (
        "Certo, vou chamar um atendente humano para continuar com você."
    )
    assert "human_requested" in result.outbound_message.warning_codes


def test_human_offer_reply_accept_and_decline(client, db_session, monkeypatch, llm_router):
    _token, company, channel, _agent = _setup(client, db_session)
    router = llm_router(
        FakePlannerProvider(
            decisions={
                "Vocês entregam na Lua?": {"route": "answer", "confidence": 0.9},
                "manda ver": {
                    "route": "human_offer_reply",
                    "confidence": 0.95,
                    "human_offer_reply": "accept",
                },
            }
        )
    )
    _chat(monkeypatch)

    offer = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês entregam na Lua?")
    )
    assert "human_offer_pending" in offer.outbound_message.warning_codes

    # "manda ver" não está na lista de regex do pipeline: só o planner entende.
    accepted = process_inbound_message(db_session, company, _inbound(channel["id"], 2, "manda ver"))

    assert "oferta de humano pendente: sim" in router.calls[-1][0].content
    assert accepted.action == ProcessingAction.WAITING_HUMAN
    assert accepted.outbound_message.content == (
        "Certo, vou chamar um atendente humano para continuar com você."
    )
    assert "human_offer_accepted" in accepted.outbound_message.warning_codes
    assert "router:human_offer_reply" in accepted.outbound_message.warning_codes


def test_human_offer_decline(client, db_session, monkeypatch, llm_router):
    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            decisions={
                "Vocês entregam na Lua?": {"route": "answer", "confidence": 0.9},
                "agora não, valeu": {
                    "route": "human_offer_reply",
                    "confidence": 0.95,
                    "human_offer_reply": "decline",
                },
            }
        )
    )
    _chat(monkeypatch)
    process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês entregam na Lua?")
    )

    declined = process_inbound_message(
        db_session, company, _inbound(channel["id"], 2, "agora não, valeu")
    )

    assert declined.action == ProcessingAction.AI_RESPONSE_PENDING
    assert declined.outbound_message.content.startswith("Tudo bem, não vou chamar")
    assert "human_offer_declined" in declined.outbound_message.warning_codes
    assert declined.conversation.status != "waiting_human"


def test_social_route_answers_without_model(client, db_session, monkeypatch, llm_router):
    from app.agent_runtime import runtime
    from app.ai import instant_responses

    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            default={"route": "social", "confidence": 0.97, "social_kind": "greeting"}
        )
    )
    chat = _chat(monkeypatch)
    forbidden = lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("detect_intent"))  # noqa: E731
    monkeypatch.setattr(instant_responses, "detect_intent", forbidden)
    monkeypatch.setattr(runtime, "classify_intent", forbidden)

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "eae meu chapa")
    )

    assert chat.calls == []
    assert result.outbound_message.content == (
        "Olá! Tudo bem? Eu sou Atendente. Como posso te ajudar hoje?"
    )
    assert result.outbound_message.warning_codes == ["router:social", "router_source:llm"]


def test_catalog_route_calls_lookup_with_sort(client, db_session, monkeypatch, llm_router):
    token, company, channel, _agent = _setup(client, db_session)
    from sqlalchemy import select

    from app.knowledge.models import KnowledgeBase

    base = db_session.scalar(select(KnowledgeBase).where(KnowledgeBase.name == "Geral"))
    for name, amount in (("Barba completa", "35.00"), ("Corte clássico", "45.00")):
        assert (
            client.post(
                f"/api/v1/knowledge/bases/{base.id}/services",
                json={
                    "name": name,
                    "price_mode": "fixed",
                    "price_amount": amount,
                    "currency": "BRL",
                    "availability": "available",
                    "duration_minutes": 30,
                },
                headers=_auth(token),
            ).status_code
            == 201
        )
    llm_router(
        FakePlannerProvider(
            default={"route": "catalog", "confidence": 0.9, "catalog_query": {"sort": "price_asc"}}
        )
    )
    chat = _chat(monkeypatch, "O mais em conta é a Barba completa, R$ 35,00.")
    queries = []
    original = catalog_lookup.lookup
    monkeypatch.setattr(
        catalog_lookup,
        "lookup",
        lambda db, company, agent, query: (
            queries.append(query) or original(db, company, agent, query)
        ),
    )

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "qual sai mais em conta?")
    )

    # O primeiro lookup é a lista de nomes do catálogo para o planner (catalog_terms).
    assert queries[-1].sort == "price_asc"
    catalog_part = chat.calls[0][-1].content.split("CATÁLOGO CONSULTADO")[1]
    assert catalog_part.index("Barba completa") < catalog_part.index("Corte clássico")
    assert result.outbound_message.content == "O mais em conta é a Barba completa, R$ 35,00."
    assert "router:catalog" in result.outbound_message.warning_codes


def test_answer_route_uses_retrieval_query(client, db_session, monkeypatch, llm_router):
    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            default={
                "route": "answer",
                "confidence": 0.9,
                "needs_retrieval": True,
                "retrieval_query": "qual é o horário de atendimento no sábado",
            }
        )
    )
    _chat(monkeypatch)
    searched = []
    original = retrieval.search_knowledge
    monkeypatch.setattr(
        retrieval,
        "search_knowledge",
        lambda db, company, agent, query, *, limit: (
            searched.append(query) or original(db, company, agent, query, limit=limit)
        ),
    )

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "e no sábado?")
    )

    assert searched == ["qual é o horário de atendimento no sábado"]
    assert result.ai_called is True
    assert "router:answer" in result.outbound_message.warning_codes


def test_low_confidence_routes_to_clarification(client, db_session, monkeypatch, llm_router):
    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            default={
                "route": "scheduling",
                "confidence": 0.3,
                "scheduling_signal": {"operation": "create"},
            }
        )
    )
    chat = _chat(monkeypatch)

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "Agenda"))

    assert chat.calls == []
    assert result.outbound_message.content.startswith("Só para eu não entender errado")
    assert "router:clarify" in result.outbound_message.warning_codes


@pytest.mark.parametrize(
    ("planner_provider", "code"),
    [
        (FakePlannerProvider(error=AIProviderError("x")), "provider_error"),
        (FakePlannerProvider(default=None), "schema_violation"),
    ],
)
def test_planner_failure_falls_back_to_deterministic(
    client, db_session, monkeypatch, llm_router, planner_provider, code
):
    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(planner_provider)
    _chat(monkeypatch)

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "Bom dia"))

    assert result.outbound_message.content.startswith("Olá! Tudo bem?")
    assert f"router_fallback:{code}" in result.outbound_message.warning_codes
    assert "router_source:fallback" in result.outbound_message.warning_codes


def test_deterministic_mode_unchanged(client, db_session, monkeypatch, llm_router):
    """CA-2: com timeout do planner, a resposta é a mesma do modo deterministic."""
    _token, company, channel, _agent = _setup(client, db_session)
    messages = (
        "Vocês abrem na sexta-feira?",
        "Bom dia",
        "Vocês entregam na Lua?",
        "pode sim",
    )
    deterministic_chat = _chat(monkeypatch)
    expected = []
    for index, message in enumerate(messages, start=1):
        result = process_inbound_message(
            db_session, company, _inbound(channel["id"], index, message)
        )
        expected.append(
            (result.action, result.outbound_message.content, result.outbound_message.warning_codes)
        )

    timeout = AIProviderError("Falha ao consultar o Ollama")
    timeout.__cause__ = httpx.ReadTimeout("lento")
    llm_router(FakePlannerProvider(error=timeout))
    llm_chat = _chat(monkeypatch)
    actual = []
    for index, message in enumerate(messages, start=1):
        result = process_inbound_message(
            db_session,
            company,
            _inbound(channel["id"], 100 + index, message).__class__(
                **{
                    **_inbound(channel["id"], 100 + index, message).__dict__,
                    "external_conversation_id": "conversation-llm",
                }
            ),
        )
        actual.append(
            (result.action, result.outbound_message.content, result.outbound_message.warning_codes)
        )

    assert len(deterministic_chat.calls) == len(llm_chat.calls)
    for (exp_action, exp_answer, exp_codes), (action, answer, codes) in zip(
        expected, actual, strict=True
    ):
        assert action == exp_action
        assert answer == exp_answer
        assert codes == [*exp_codes, "router_source:fallback", "router_fallback:timeout"]
