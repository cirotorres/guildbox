"""Casos versionados do roteador por inferência (spec 0008 §6, CA-12)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent_runtime import replies, runtime
from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.planner import PlannerDecision, PlannerRoute

pytestmark = pytest.mark.no_db

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "evaluations/router_cases.json").read_text()
)


def _has_state(case: dict) -> bool:
    state = case.get("state") or {}
    return bool(case.get("history")) or any(
        state.get(key) for key in ("human_offer_pending", "scheduling_session_state")
    )


def test_router_cases_file_is_valid_and_has_minimums() -> None:
    ids = [case["id"] for case in CASES]

    assert len(ids) == len(set(ids))
    assert len(CASES) >= 80
    assert sum(1 for case in CASES if _has_state(case)) >= 30
    assert sum(1 for case in CASES if case.get("converted_from")) == 50
    routes = {route.value for route in PlannerRoute}
    for case in CASES:
        assert case["message"].strip(), case["id"]
        assert case["group"], case["id"]
        assert case["expected"]["route"] in routes, case["id"]
        for turn in case.get("history", []):
            assert turn["role"] in {"user", "assistant"}, case["id"]
        # O esperado é um subconjunto válido de PlannerDecision.
        PlannerDecision.model_validate({"confidence": 1.0, **case["expected"]})
    assert routes == {case["expected"]["route"] for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_each_route_reaches_expected_capability_with_fake_planner(case, monkeypatch) -> None:
    decision = PlannerDecision.model_validate({"confidence": 0.9, **case["expected"]})
    calls: list[tuple[str, dict]] = []

    def fake_ai(_context, **kwargs):
        calls.append(("ai", kwargs))
        return AgentTurnResult(
            kind=AgentTurnKind.AI_RESPONSE,
            answer="modelo",
            needs_human=False,
            capability=AgentCapabilityKind.AI,
            ai_called=True,
        )

    class FakeV2:
        def handle(self, context):
            calls.append(("scheduling", {"signal": context.planner.scheduling_signal}))
            signal = context.planner.scheduling_signal
            if signal is not None and signal.operation == "info":
                return None
            return AgentTurnResult(
                kind=AgentTurnKind.APPOINTMENT_RESPONSE,
                answer="agenda",
                needs_human=False,
                capability=AgentCapabilityKind.APPOINTMENT,
            )

    monkeypatch.setattr(runtime, "_run_ai_turn", fake_ai)
    monkeypatch.setattr(runtime, "AppointmentCapabilityV2", FakeV2)
    monkeypatch.setattr(runtime.catalog_lookup, "catalog_terms", lambda *_a: [])
    agent = SimpleNamespace(name="Bia")
    context = SimpleNamespace(
        agent=agent,
        db=None,
        company=None,
        inbound_message=SimpleNamespace(content=case["message"]),
        planner=decision,
    )
    pending = bool((case.get("state") or {}).get("human_offer_pending"))

    result = runtime._execute_route(context, decision, human_offer_pending=pending)

    route = decision.route
    called = [name for name, _kwargs in calls]
    if route == PlannerRoute.HUMAN or (
        route == PlannerRoute.HUMAN_OFFER_REPLY and decision.human_offer_reply == "accept"
    ):
        assert (result.kind, result.answer, called) == (
            AgentTurnKind.WAITING_HUMAN, replies.HUMAN_HANDOFF_MESSAGE, []
        )
    elif route == PlannerRoute.HUMAN_OFFER_REPLY:
        assert result.answer == replies.HUMAN_OFFER_DECLINED_MESSAGE and called == []
    elif route == PlannerRoute.SOCIAL:
        assert result.answer == replies.social_reply(decision.social_kind or "greeting", agent)
        assert called == []
    elif route == PlannerRoute.CLARIFY:
        assert result.answer == replies.CLARIFICATION_MESSAGE and called == []
    elif route == PlannerRoute.SCHEDULING:
        signal = decision.scheduling_signal
        if signal is not None and signal.operation == "info":
            assert called == ["scheduling", "ai"]
            assert calls[1][1]["catalog_query"] is None
        else:
            assert called == ["scheduling"]
            assert result.capability == AgentCapabilityKind.APPOINTMENT
    elif route == PlannerRoute.CATALOG:
        assert called == ["ai"]
        kwargs = calls[0][1]
        assert kwargs["planner_routed"] is True
        assert kwargs["catalog_query"] is not None
        expected_sort = (case["expected"].get("catalog_query") or {}).get("sort")
        if expected_sort:
            assert kwargs["catalog_query"].sort == expected_sort
    else:
        assert route == PlannerRoute.ANSWER
        assert called == ["ai"]
        assert calls[0][1]["catalog_query"] is None
        assert calls[0][1]["planner_routed"] is True
