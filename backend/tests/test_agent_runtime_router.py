"""Runtime com AGENT_ROUTER=llm: guardrails pré, planner e executor (spec 0008 §4)."""

import json
from decimal import Decimal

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
    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            default={"route": "social", "confidence": 0.97, "social_kind": "greeting"}
        )
    )
    chat = _chat(monkeypatch)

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


def _add_services(client, db_session, token, items):
    from sqlalchemy import select

    from app.knowledge.models import KnowledgeBase

    base = db_session.scalar(select(KnowledgeBase).where(KnowledgeBase.name == "Geral"))
    for name, amount in items:
        assert client.post(
            f"/api/v1/knowledge/bases/{base.id}/services",
            json={"name": name, "price_mode": "fixed", "price_amount": amount,
                  "currency": "BRL", "availability": "available", "duration_minutes": 30},
            headers=_auth(token),
        ).status_code == 201


def _record_lookups(monkeypatch) -> list:
    queries = []
    original = catalog_lookup.lookup
    monkeypatch.setattr(
        catalog_lookup,
        "lookup",
        lambda db, company, agent, query: (
            queries.append(query) or original(db, company, agent, query)
        ),
    )
    return queries


def test_catalog_route_uses_exactly_the_planner_payload(
    client, db_session, monkeypatch, llm_router
):
    token, company, channel, _agent = _setup(client, db_session)
    _add_services(client, db_session, token, [("Barba completa", "35.00")])
    payload = {"text": "barba", "kind": "service", "category": "Barba",
               "max_price": 50, "min_price": 10, "sort": "price_asc"}
    llm_router(FakePlannerProvider(
        default={"route": "catalog", "confidence": 0.9, "catalog_query": payload}
    ))
    _chat(monkeypatch, "A Barba completa custa R$ 35,00.")
    queries = _record_lookups(monkeypatch)

    process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "tem algo mais em conta até 30 reais?")
    )

    assert queries[-1] == catalog_lookup.CatalogLookupQuery(
        text="barba", kind="service", category="Barba", max_price=Decimal("50"),
        min_price=Decimal("10"), sort="price_asc",
    )


def test_catalog_route_without_payload_does_not_reinterpret_the_message(
    client, db_session, monkeypatch, llm_router
):
    """R2-F3: sem `catalog_query`, consulta neutra (spec 0006 §1), não regex da 0006."""
    token, company, channel, _agent = _setup(client, db_session)
    _add_services(client, db_session, token, [("Barba completa", "35.00"),
                                              ("Corte clássico", "45.00")])
    llm_router(FakePlannerProvider(default={"route": "catalog", "confidence": 0.9}))
    chat = _chat(monkeypatch, "Temos Barba completa e Corte clássico.")
    queries = _record_lookups(monkeypatch)

    result = process_inbound_message(
        db_session, company,
        _inbound(channel["id"], 1, "qual o serviço de barba mais barato até 40 reais?"),
    )

    assert queries[-1] == catalog_lookup.CatalogLookupQuery(text=None)
    catalog_part = chat.calls[0][-1].content.split("CATÁLOGO CONSULTADO")[1]
    assert "Barba completa" in catalog_part and "Corte clássico" in catalog_part
    assert "router:catalog" in result.outbound_message.warning_codes
    assert not hasattr(catalog_lookup, "query_from_message")


def test_catalog_follow_up_comes_from_planner_with_history(
    client, db_session, monkeypatch, llm_router
):
    token, company, channel, _agent = _setup(client, db_session)
    _add_services(client, db_session, token, [("Barba completa", "35.00"),
                                              ("Corte clássico", "45.00")])
    router = llm_router(FakePlannerProvider(decisions={
        "quanto custa a barba?": {"route": "catalog", "confidence": 0.9,
                                  "catalog_query": {"text": "barba"}},
        "e o corte?": {"route": "catalog", "confidence": 0.9,
                       "catalog_query": {"text": "corte"}},
    }))
    _chat(monkeypatch, "Certo.")
    queries = _record_lookups(monkeypatch)

    process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "quanto custa a barba?")
    )
    process_inbound_message(db_session, company, _inbound(channel["id"], 2, "e o corte?"))

    follow_up = router.calls[-1]
    assert [message.content for message in follow_up[1:]][:2] == [
        "quanto custa a barba?", "Certo."
    ]
    assert queries[-1] == catalog_lookup.CatalogLookupQuery(text="corte")


def test_catalog_route_without_payload_stays_in_tenant(
    client, db_session, monkeypatch, llm_router
):
    token, company, channel, _agent = _setup(client, db_session)
    _add_services(client, db_session, token, [("Barba completa", "35.00")])
    other = client.post(
        "/api/v1/auth/signup",
        json={"company_name": "Loja B", "owner_name": "Outro",
              "email": "other@example.com", "password": "supersecret"},
    ).json()["access_token"]
    other_base = client.post(
        "/api/v1/knowledge/bases", json={"name": "Geral B"}, headers=_auth(other)
    ).json()
    assert client.post(
        f"/api/v1/knowledge/bases/{other_base['id']}/services",
        json={"name": "Barba da concorrência", "price_mode": "fixed", "price_amount": "1.00",
              "currency": "BRL", "availability": "available"},
        headers=_auth(other),
    ).status_code == 201
    llm_router(FakePlannerProvider(default={"route": "catalog", "confidence": 0.9}))
    chat = _chat(monkeypatch, "Temos Barba completa.")

    process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "quais serviços vocês têm?")
    )

    prompt = "\n".join(message.content for message in chat.calls[0])
    assert "Barba completa" in prompt
    assert "concorrência" not in prompt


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


def _planner_failures():
    timeout = AIProviderError("Falha ao consultar o Ollama")
    timeout.__cause__ = httpx.ReadTimeout("lento")
    return [
        ("timeout", FakePlannerProvider(error=timeout)),
        ("provider_error", FakePlannerProvider(error=AIProviderError("HTTP 500"))),
        ("invalid_json", _RawPlanner("isto não é json")),
        ("schema_violation", _RawPlanner('{"route": "answer"}')),
    ]


class _RawPlanner(FakePlannerProvider):
    def __init__(self, raw: str) -> None:
        super().__init__()
        self.raw = raw

    def chat(self, messages, *, response_format=None):
        self.calls.append(list(messages))
        return AICompletion(
            content=self.raw, provider="fake", model="router", usage=AICompletionUsage()
        )


@pytest.mark.parametrize(
    ("code", "planner_provider"), _planner_failures(), ids=[code for code, _ in _planner_failures()]
)
def test_planner_failure_uses_safe_explicit_fallback(
    client, db_session, monkeypatch, llm_router, code, planner_provider
):
    """Emenda E5: sem roteador determinístico, a falha do planner é segura e explícita."""
    from app.agent_runtime import replies, runtime

    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(planner_provider)
    chat = _chat(monkeypatch)
    monkeypatch.setattr(
        runtime.AppointmentCapabilityV2,
        "handle",
        lambda *_a: (_ for _ in ()).throw(AssertionError("agenda não roda")),
    )

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês abrem na sexta-feira?")
    )

    assert chat.calls == []
    assert result.action == ProcessingAction.AI_RESPONSE_PENDING
    assert result.outbound_message.content == replies.PLANNER_FAILURE_MESSAGE
    assert result.outbound_message.needs_human is False
    assert result.outbound_message.warning_codes == [
        "planner_unavailable",
        "router_source:fallback",
        f"router_fallback:{code}",
    ]
    assert result.conversation.status not in ("waiting_human", "human_active")


def test_slow_planner_hits_deadline_and_uses_e5_fallback(
    client, db_session, monkeypatch, llm_router
):
    """R2-F4: prazo total do planner → `timeout`, fallback E5, telemetria e duração limitada."""
    import threading
    import time

    from sqlalchemy import select

    from app.agent_runtime import replies, runtime
    from app.ai.models import AIUsageOrigin, AIUsageRecord

    _token, company, channel, _agent = _setup(client, db_session)
    release = threading.Event()

    class SlowPlanner(FakePlannerProvider):
        def chat(self, messages, *, response_format=None):
            release.wait(3)
            return super().chat(messages, response_format=response_format)

    llm_router(SlowPlanner(default={"route": "answer", "confidence": 1}))
    monkeypatch.setattr(get_settings(), "agent_router_timeout_seconds", 0.5)
    chat = _chat(monkeypatch)
    monkeypatch.setattr(
        runtime.AppointmentCapabilityV2,
        "handle",
        lambda *_a: (_ for _ in ()).throw(AssertionError("agenda não roda")),
    )

    started = time.monotonic()
    try:
        result = process_inbound_message(
            db_session, company, _inbound(channel["id"], 1, "Vocês abrem na sexta-feira?")
        )
        elapsed = time.monotonic() - started
    finally:
        release.set()

    assert elapsed < 2.0
    assert chat.calls == []
    assert result.outbound_message.content == replies.PLANNER_FAILURE_MESSAGE
    assert result.outbound_message.warning_codes == [
        "planner_unavailable", "router_source:fallback", "router_fallback:timeout"
    ]
    record = db_session.scalar(
        select(AIUsageRecord).where(AIUsageRecord.origin == AIUsageOrigin.ROUTER)
    )
    assert record.failure_code == "timeout"
    assert 400 <= record.measured_duration_ms < 2000


def test_planner_down_keeps_explicit_human_path_and_ignores_offer_regex(
    client, db_session, monkeypatch, llm_router
):
    from app.agent_runtime import replies

    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(
        FakePlannerProvider(
            decisions={"Vocês entregam na Lua?": {"route": "answer", "confidence": 0.9}}
        )
    )
    _chat(monkeypatch)
    process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês entregam na Lua?")
    )
    router = llm_router(FakePlannerProvider(error=AIProviderError("HTTP 503")))

    # "sim" com oferta pendente não vira handoff por regex: o planner caiu.
    offer = process_inbound_message(db_session, company, _inbound(channel["id"], 2, "sim"))
    assert offer.outbound_message.content == replies.PLANNER_FAILURE_MESSAGE
    assert "falar com um atendente" in replies.PLANNER_FAILURE_MESSAGE
    # A instrução da mensagem leva ao guardrail pré-planner, que não depende dele.
    human = process_inbound_message(
        db_session, company, _inbound(channel["id"], 3, "quero falar com um atendente")
    )
    assert human.action == ProcessingAction.WAITING_HUMAN
    assert len(router.calls) == 1


def test_tools_mode_then_planner_failure_ends_in_safe_fallback(
    client, db_session, monkeypatch, llm_router
):
    from app.agent_runtime import replies
    from app.ai.provider import AIProviderToolsUnsupportedError

    _token, company, channel, _agent = _setup(client, db_session)
    llm_router(FakePlannerProvider(error=AIProviderError("HTTP 500")))
    monkeypatch.setattr(get_settings(), "agent_router", "tools")

    class NoTools:
        def chat(self, messages, *, response_format=None, tools=None):
            raise AIProviderToolsUnsupportedError("sem tools")

    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: NoTools())

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 1, "oi"))

    assert result.outbound_message.content == replies.PLANNER_FAILURE_MESSAGE
    assert result.outbound_message.warning_codes == [
        "planner_unavailable",
        "router_source:fallback",
        "router_fallback:provider_error",
        "router_fallback:tools_unsupported",
    ]
