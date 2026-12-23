"""Contrato e execução do planner do roteador por inferência (spec 0008 §1-3)."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.agent_runtime.planner import (
    PlannerDecision,
    PlannerInput,
    PlannerRoute,
    PlannerState,
    build_planner_messages,
    plan_turn,
    planner_response_format,
)
from app.ai.provider import AICompletion, AICompletionUsage, AIProviderError, ChatMessage
from app.core.config import get_settings

pytestmark = pytest.mark.no_db


class FakePlannerProvider:
    def __init__(self, content: str | None = None, error: Exception | None = None) -> None:
        self.content = content
        self.error = error
        self.calls: list[tuple[list[ChatMessage], dict | None]] = []

    def chat(self, messages, *, response_format=None):
        self.calls.append((list(messages), response_format))
        if self.error is not None:
            raise self.error
        return AICompletion(
            content=self.content or "",
            provider="fake",
            model="fake-router",
            usage=AICompletionUsage(input_tokens=5, output_tokens=3, total_tokens=8),
        )


def _input(**overrides) -> PlannerInput:
    values = {
        "message": "qual o mais barato de barba?",
        "history": [],
        "state": PlannerState(
            human_offer_pending=False,
            scheduling_session_state=None,
            scheduling_memory_summary=None,
        ),
        "business_name": "Barbearia do Zé",
        "catalog_hint": ["Barba completa", "Corte clássico", "Barba"],
        "appointments_enabled": True,
    }
    values.update(overrides)
    return PlannerInput(**values)


def _walk_objects(schema: dict):
    if isinstance(schema, dict):
        if schema.get("type") == "object" or "properties" in schema:
            yield schema
        for value in schema.values():
            yield from _walk_objects(value)
    elif isinstance(schema, list):
        for item in schema:
            yield from _walk_objects(item)


def test_decision_schema_has_additional_properties_false() -> None:
    schema = planner_response_format()

    objects = list(_walk_objects(schema))
    assert objects
    assert all(item.get("additionalProperties") is False for item in objects)
    assert "$ref" not in json.dumps(schema)
    assert set(schema["properties"]["route"]["enum"]) == {route.value for route in PlannerRoute}
    assert schema["required"] == ["route", "confidence"]


def test_decision_rejects_unknown_route_and_extra_field() -> None:
    with pytest.raises(ValidationError):
        PlannerDecision.model_validate({"route": "sell", "confidence": 0.9})
    with pytest.raises(ValidationError):
        PlannerDecision.model_validate({"route": "answer", "confidence": 0.9, "extra": 1})
    with pytest.raises(ValidationError):
        PlannerDecision.model_validate(
            {"route": "catalog", "confidence": 0.9, "catalog_query": {"sort": "x"}}
        )
    decision = PlannerDecision.model_validate({"route": "social", "confidence": 1})
    assert decision.reason == ""
    assert decision.needs_retrieval is False


def test_plan_turn_sends_format_and_parses_decision() -> None:
    provider = FakePlannerProvider(
        json.dumps(
            {
                "route": "catalog",
                "confidence": 0.92,
                "needs_retrieval": True,
                "retrieval_query": "barba preço",
                "catalog_query": {"text": "barba", "sort": "price_asc"},
                "reason": "preço de item",
            }
        )
    )

    outcome = plan_turn(_input(), settings=get_settings(), provider=provider)

    assert outcome.source == "llm"
    assert outcome.error_code is None
    assert outcome.decision.route == PlannerRoute.CATALOG
    assert outcome.decision.catalog_query.sort == "price_asc"
    assert outcome.decision.catalog_query.text == "barba"
    assert outcome.latency_ms >= 0
    _messages, response_format = provider.calls[0]
    assert response_format == planner_response_format()


@pytest.mark.parametrize(
    ("provider", "error_code"),
    [
        (
            FakePlannerProvider(
                error=AIProviderError("timeout").with_traceback(None)
            ),
            "provider_error",
        ),
        (FakePlannerProvider("isto não é json"), "invalid_json"),
        (FakePlannerProvider('{"route": "answer"}'), "schema_violation"),
        (FakePlannerProvider('{"route": "vender", "confidence": 0.9}'), "schema_violation"),
        (
            FakePlannerProvider('{"route": "answer", "confidence": 0.9, "campo_extra": true}'),
            "schema_violation",
        ),
        (FakePlannerProvider("[1, 2]"), "schema_violation"),
    ],
)
def test_plan_turn_fallback_on_timeout_invalid_json_schema_violation(
    provider, error_code
) -> None:
    outcome = plan_turn(_input(), settings=get_settings(), provider=provider)

    assert outcome.source == "fallback"
    assert outcome.decision is None
    assert outcome.error_code == error_code


def test_plan_turn_classifies_timeout() -> None:
    timeout = AIProviderError("Falha ao consultar o Ollama")
    timeout.__cause__ = httpx.ReadTimeout("lento")
    outcome = plan_turn(
        _input(), settings=get_settings(), provider=FakePlannerProvider(error=timeout)
    )

    assert outcome.source == "fallback"
    assert outcome.error_code == "timeout"


def test_plan_turn_accepts_json_inside_code_fence() -> None:
    provider = FakePlannerProvider('```json\n{"route": "human", "confidence": 0.99}\n```')

    outcome = plan_turn(_input(), settings=get_settings(), provider=provider)

    assert outcome.source == "llm"
    assert outcome.decision.route == PlannerRoute.HUMAN


def test_low_confidence_becomes_clarify_keeping_fields() -> None:
    provider = FakePlannerProvider(
        json.dumps(
            {
                "route": "scheduling",
                "confidence": 0.3,
                "scheduling_signal": {"operation": "create", "date_text": "amanhã"},
            }
        )
    )

    outcome = plan_turn(_input(message="amanhã"), settings=get_settings(), provider=provider)

    assert outcome.source == "llm"
    assert outcome.decision.route == PlannerRoute.CLARIFY
    assert outcome.decision.confidence == 0.3
    assert outcome.decision.scheduling_signal.date_text == "amanhã"
    assert outcome.original_route == PlannerRoute.SCHEDULING


def test_prompt_includes_state_and_catalog_hint() -> None:
    history = [
        ChatMessage("user", "quero cortar"),
        ChatMessage("assistant", "Tenho 10h ou 14h. Qual prefere?"),
    ]
    planner_input = _input(
        message="pode ser às 10",
        history=history,
        state=PlannerState(
            human_offer_pending=True,
            scheduling_session_state="offering_slots",
            scheduling_memory_summary="serviço: Corte; data: 12/10; 2 horários ofertados",
        ),
    )

    messages = build_planner_messages(planner_input)

    system = messages[0]
    assert system.role == "system"
    assert "human_offer_reply" in system.content
    assert "Barbearia do Zé" in system.content
    assert "Barba completa" in system.content
    assert "oferta de humano pendente: sim" in system.content
    assert "sessão de agenda: offering_slots" in system.content
    assert "serviço: Corte; data: 12/10; 2 horários ofertados" in system.content
    assert "agendamento habilitado: sim" in system.content
    assert [(m.role, m.content) for m in messages[1:3]] == [
        ("user", "quero cortar"),
        ("assistant", "Tenho 10h ou 14h. Qual prefere?"),
    ]
    assert messages[-1] == ChatMessage("user", "pode ser às 10")


def test_prompt_limits_catalog_hint_and_history() -> None:
    hint = [f"Item {index}" for index in range(30)]
    history = [ChatMessage("user", f"m{index}") for index in range(20)]

    messages = build_planner_messages(_input(catalog_hint=hint, history=history), history_limit=6)

    assert "Item 14" in messages[0].content
    assert "Item 15" not in messages[0].content
    assert [m.content for m in messages[1:-1]] == [f"m{index}" for index in range(14, 20)]


def test_plan_turn_enforces_total_deadline_over_slow_http_provider() -> None:
    """R2-F4: o timeout do httpx vale por fase; o planner precisa de prazo total.

    O transporte responde depois de 3 s sem violar nenhuma fase isolada (o
    `MockTransport` nem aplica timeouts), então só um prazo do planner corta.
    """
    import threading
    import time

    from app.ai.provider import OllamaProvider
    from app.core.config import Settings

    release = threading.Event()

    def slow(request: httpx.Request) -> httpx.Response:
        release.wait(3)
        return httpx.Response(200, json={
            "model": "router", "message": {"role": "assistant",
                                           "content": '{"route": "answer", "confidence": 1}'},
        })

    settings = Settings(_env_file=None, agent_router_timeout_seconds=0.5)
    provider = OllamaProvider(
        base_url="https://router.test", api_key="k", chat_model="router", embedding_model="e",
        timeout_seconds=settings.agent_router_timeout_seconds,
        transport=httpx.MockTransport(slow),
    )
    started = time.monotonic()
    try:
        outcome = plan_turn(_input(), settings=settings, provider=provider)
        elapsed = time.monotonic() - started
    finally:
        release.set()

    assert outcome.decision is None
    assert outcome.source == "fallback"
    assert outcome.error_code == "timeout"
    assert elapsed < 1.5
    assert 400 <= outcome.latency_ms < 1500


def test_plan_turn_deadline_keeps_provider_errors_and_fast_answers() -> None:
    from app.core.config import Settings

    settings = Settings(_env_file=None, agent_router_timeout_seconds=0.5)
    ok = plan_turn(
        _input(), settings=settings,
        provider=FakePlannerProvider('{"route": "catalog", "confidence": 0.9}'),
    )
    failed = plan_turn(
        _input(), settings=settings, provider=FakePlannerProvider(error=AIProviderError("500"))
    )

    assert ok.decision is not None and ok.decision.route == PlannerRoute.CATALOG
    assert failed.error_code == "provider_error"
