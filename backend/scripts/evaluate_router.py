"""Avalia o planner do roteador contra evaluations/router_cases.json (spec 0008 §6).

Uso no container:
    python /app/scripts/evaluate_router.py                 # provider real (AGENT_ROUTER_*)
    python /app/scripts/evaluate_router.py --json --check  # JSON e código 1 fora da meta
    python /app/scripts/evaluate_router.py --group human_offer
    python /app/scripts/evaluate_router.py --id offer_001
    python /app/scripts/evaluate_router.py --provider fake # oráculo, sem rede (testes)
    python /app/scripts/evaluate_router.py --mode tools    # modo tools (modelo principal)

No modo `tools` (spec 0009) o modelo principal recebe as ferramentas e a
avaliação compara a ferramenta escolhida com a rota esperada: catalog →
lookup_catalog, scheduling → open_scheduling (info também aceita
search_knowledge), human → request_human, human_offer_reply →
reply_human_offer, answer → search_knowledge, social/clarify → sem ferramenta.

Campos de `expected` são comparados por subconjunto (só os informados).
Meta para trocar o default (spec 0008 §6): acurácia ≥ 95 % nas 50 frases
convertidas, ≥ 90 % nos casos com estado, p95 ≤ 2,5 s e fallback ≤ 3 %.
"""

import argparse
import json
import math
import sys
from pathlib import Path
from time import monotonic_ns
from types import SimpleNamespace
from typing import Any

from app.agent_runtime.planner import PlannerInput, PlannerState, _is_timeout, plan_turn
from app.agent_runtime.tools import tool_schemas
from app.ai import context_builder
from app.ai.provider import (
    AICompletion,
    AICompletionUsage,
    AIProviderError,
    AIProviderToolsUnsupportedError,
    ChatMessage,
    ToolCall,
    build_ai_provider,
    build_router_provider,
)
from app.core.config import get_settings

CASES_PATH = Path(__file__).resolve().parents[1] / "evaluations/router_cases.json"
BUSINESS_NAME = "Barbearia Vintage"
# Mesmo catálogo da barbearia demo (`seed_barbershop_knowledge_demo.py`).
CATALOG_HINT = [
    "Corte clássico",
    "Corte degradê",
    "Barba completa",
    "Combo corte e barba",
    "Corte infantil",
    "Hidratação capilar",
    "Pomada Modeladora Matte",
    "Óleo para Barba Lenhador",
    "Balm Pós-Barba Calm",
    "Shampoo Anticaspa",
    "Corte",
    "Barba",
    "Tratamentos",
    "Produtos",
]
GATE = {
    "converted_accuracy": 0.95,
    "state_accuracy": 0.90,
    "p95_ms": 2500,
    "fallback_rate": 0.03,
}


class OracleProvider:
    """Devolve o esperado de cada caso: valida o script sem modelo."""

    def __init__(self, cases: list[dict]) -> None:
        self.by_message = {case["message"]: case["expected"] for case in cases}

    def chat(self, messages, *, response_format=None):
        expected = self.by_message[messages[-1].content]
        return AICompletion(
            content=json.dumps({"confidence": 1.0, **expected}),
            provider="fake",
            model="oracle",
            usage=AICompletionUsage(),
        )


_TOOL_PRIORITY = (
    "request_human",
    "reply_human_offer",
    "open_scheduling",
    "lookup_catalog",
    "search_knowledge",
)


class OracleToolsProvider:
    """Devolve a ferramenta que corresponde ao esperado de cada caso."""

    def __init__(self, cases: list[dict]) -> None:
        self.by_message = {case["message"]: case["expected"] for case in cases}

    def chat(self, messages, *, response_format=None, tools=None):
        expected = self.by_message[messages[-1].content.split("MENSAGEM DO CLIENTE:\n")[-1]]
        route = expected["route"]
        calls = {
            "catalog": [ToolCall("lookup_catalog", expected.get("catalog_query") or {})],
            "scheduling": [
                ToolCall(
                    "open_scheduling", expected.get("scheduling_signal") or {"operation": "create"}
                )
            ],
            "human": [ToolCall("request_human", {})],
            "human_offer_reply": [
                ToolCall("reply_human_offer", {"reply": expected.get("human_offer_reply")})
            ],
            "answer": [ToolCall("search_knowledge", {"query": "pergunta"})],
        }.get(route, [])
        return AICompletion(
            content="" if calls else "Olá!",
            provider="fake",
            model="oracle-tools",
            usage=AICompletionUsage(),
            tool_calls=calls,
        )


def tools_decision(tool_calls: list[ToolCall]) -> dict:
    """Rota equivalente à ferramenta de maior precedência chamada."""
    by_name = {call.name: call for call in tool_calls}
    for name in _TOOL_PRIORITY:
        call = by_name.get(name)
        if call is None:
            continue
        if name == "request_human":
            return {"route": "human"}
        if name == "reply_human_offer":
            return {"route": "human_offer_reply", "human_offer_reply": call.arguments.get("reply")}
        if name == "open_scheduling":
            return {"route": "scheduling", "scheduling_signal": dict(call.arguments)}
        if name == "lookup_catalog":
            return {"route": "catalog", "catalog_query": dict(call.arguments)}
        return {"route": "answer"}
    return {"route": "direct"}


def tools_matches(expected: dict, got: dict) -> bool:
    route = expected["route"]
    if route in ("social", "clarify"):
        return got["route"] == "direct"
    if route == "scheduling":
        operation = (expected.get("scheduling_signal") or {}).get("operation")
        if operation == "info" and got["route"] == "answer":
            return True
    subset = {key: value for key, value in expected.items() if key != "social_kind"}
    return matches(subset, got)


def tools_messages(case: dict) -> list[ChatMessage]:
    from app.agent_runtime.runtime import _TOOLS_INSTRUCTIONS

    state = case.get("state") or {}
    agent = SimpleNamespace(
        name="Bia",
        objective="Atender clientes da barbearia.",
        personality="Simpática e objetiva.",
        communication_tone="Leve",
        behavior_rules=[],
        emoji_usage="few",
        disclosure=None,
        handoff_rules=[],
        forbidden_topics=[],
        never_promise=[],
        profile_extra_context=None,
        profile_excluded_fields=[],
    )
    profile = SimpleNamespace(public_name=BUSINESS_NAME, main_offers=CATALOG_HINT[:10])
    history = [
        {"sender": "customer" if turn["role"] == "user" else "agent", "content": turn["content"]}
        for turn in case.get("history", [])
    ]
    extra = (
        f"{_TOOLS_INSTRUCTIONS}\nESTADO: oferta de humano pendente: "
        f"{'sim' if state.get('human_offer_pending') else 'não'}; sessão de agenda: "
        f"{state.get('scheduling_session_state') or 'nenhuma'}; "
        f"agendamento habilitado: {'sim' if case.get('appointments_enabled', True) else 'não'}"
    )
    return context_builder.build_agent_messages(
        agent,
        profile,
        case["message"],
        [],
        history,
        budgets=context_builder.ContextBudgets.from_total(12_000),
        extra_system=extra,
    ).messages


def evaluate_tools(cases: list[dict], *, provider, provider_name: str, model: str) -> dict:
    schemas = tool_schemas()
    results = []
    for case in cases:
        started = monotonic_ns()
        error_code = None
        got = None
        try:
            completion = provider.chat(tools_messages(case), tools=schemas)
            got = tools_decision(completion.tool_calls)
        except AIProviderToolsUnsupportedError:
            error_code = "tools_unsupported"
        except (AIProviderError, ValueError) as exc:
            error_code = "timeout" if _is_timeout(exc) else "provider_error"
        results.append(
            {
                "id": case["id"],
                "group": case["group"],
                "converted": bool(case.get("converted_from")),
                "state": has_state(case),
                "ok": got is not None and tools_matches(case["expected"], got),
                "fallback": got is None,
                "error_code": error_code,
                "error_detail": None,
                "latency_ms": max(0, (monotonic_ns() - started) // 1_000_000),
                "message": case["message"],
                "expected": case["expected"],
                "got": got,
            }
        )
    return report(results, provider_name=provider_name, model=model, mode="tools")


def load_cases(*, group: str | None = None, case_id: str | None = None) -> list[dict]:
    cases = json.loads(CASES_PATH.read_text())
    if group:
        cases = [case for case in cases if case["group"] == group]
    if case_id:
        cases = [case for case in cases if case["id"] == case_id]
    return cases


def has_state(case: dict) -> bool:
    state = case.get("state") or {}
    return bool(case.get("history")) or any(
        state.get(key) for key in ("human_offer_pending", "scheduling_session_state")
    )


def matches(expected: Any, got: Any) -> bool:
    """`expected` ⊆ `got`, recursivo; números comparados como float."""
    if isinstance(expected, dict):
        return isinstance(got, dict) and all(
            matches(value, got.get(key)) for key, value in expected.items()
        )
    if isinstance(expected, int | float) and isinstance(got, int | float):
        return math.isclose(float(expected), float(got))
    return expected == got


def planner_input(case: dict) -> PlannerInput:
    state = case.get("state") or {}
    return PlannerInput(
        message=case["message"],
        history=[ChatMessage(turn["role"], turn["content"]) for turn in case.get("history", [])],
        state=PlannerState(
            human_offer_pending=bool(state.get("human_offer_pending")),
            scheduling_session_state=state.get("scheduling_session_state"),
            scheduling_memory_summary=state.get("scheduling_memory_summary"),
        ),
        business_name=BUSINESS_NAME,
        catalog_hint=CATALOG_HINT,
        appointments_enabled=case.get("appointments_enabled", True),
    )


def evaluate(
    cases: list[dict], *, provider, provider_name: str, model: str, mode: str = "llm"
) -> dict:
    settings = get_settings()
    results = []
    for case in cases:
        outcome = plan_turn(planner_input(case), settings=settings, provider=provider)
        got = outcome.decision.model_dump(mode="json") if outcome.decision else None
        results.append(
            {
                "id": case["id"],
                "group": case["group"],
                "converted": bool(case.get("converted_from")),
                "state": has_state(case),
                "ok": got is not None and matches(case["expected"], got),
                "fallback": outcome.decision is None,
                "error_code": outcome.error_code,
                "error_detail": outcome.error_detail,
                "latency_ms": outcome.latency_ms,
                "message": case["message"],
                "expected": case["expected"],
                "got": got,
            }
        )
    return report(results, provider_name=provider_name, model=model, mode=mode)


def _accuracy(items: list[dict]) -> float | None:
    return round(sum(item["ok"] for item in items) / len(items), 4) if items else None


def _percentile(values: list[int], percentile: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[index]


def report(results: list[dict], *, provider_name: str, model: str, mode: str) -> dict:
    latencies = [item["latency_ms"] for item in results]
    groups: dict[str, dict] = {}
    for item in results:
        groups.setdefault(item["group"], []).append(item)
    summary = {
        "mode": mode,
        "provider": provider_name,
        "model": model,
        "total": len(results),
        "accuracy": _accuracy(results),
        "converted_accuracy": _accuracy([item for item in results if item["converted"]]),
        "state_accuracy": _accuracy([item for item in results if item["state"]]),
        "fallback_rate": round(sum(item["fallback"] for item in results) / len(results), 4)
        if results
        else 0.0,
        "p50_ms": _percentile(latencies, 0.50),
        "p95_ms": _percentile(latencies, 0.95),
        "groups": {
            name: {"total": len(items), "accuracy": _accuracy(items)}
            for name, items in sorted(groups.items())
        },
        "failures": [
            {
                key: item[key]
                for key in ("id", "message", "expected", "got", "error_code", "error_detail")
            }
            for item in results
            if not item["ok"]
        ],
    }
    checks = {
        "converted_accuracy": summary["converted_accuracy"] is None
        or summary["converted_accuracy"] >= GATE["converted_accuracy"],
        "state_accuracy": summary["state_accuracy"] is None
        or summary["state_accuracy"] >= GATE["state_accuracy"],
        "p95_ms": summary["p95_ms"] <= GATE["p95_ms"],
        "fallback_rate": summary["fallback_rate"] <= GATE["fallback_rate"],
    }
    summary["gate"] = {"targets": GATE, "checks": checks, "passed": all(checks.values())}
    return summary


def print_text(summary: dict) -> None:
    print(f"Roteador {summary['mode']} — {summary['provider']}/{summary['model']}")
    print(f"Casos: {summary['total']}")
    print(f"Acurácia geral: {summary['accuracy']}")
    print(f"Acurácia nas 50 convertidas: {summary['converted_accuracy']}")
    print(f"Acurácia nos casos com estado: {summary['state_accuracy']}")
    print(f"Latência p50/p95: {summary['p50_ms']} ms / {summary['p95_ms']} ms")
    print(f"Fallback: {summary['fallback_rate']:.2%}")
    print("Por grupo:")
    for name, group in summary["groups"].items():
        print(f"- {name}: {group['accuracy']} ({group['total']})")
    if summary["failures"]:
        print("Falhas:")
        for failure in summary["failures"]:
            print(
                f"- {failure['id']}: {failure['message']!r} esperado={failure['expected']} "
                f"obtido={failure['got']} erro={failure['error_code']}"
            )
    print(f"Meta: {'ATINGIDA' if summary['gate']['passed'] else 'NÃO atingida'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("ollama", "fake"), default="ollama")
    parser.add_argument("--mode", choices=("llm", "tools"), default="llm")
    parser.add_argument("--group")
    parser.add_argument("--id", dest="case_id")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true", help="código 1 se a meta falhar")
    args = parser.parse_args(argv)

    cases = load_cases(group=args.group, case_id=args.case_id)
    settings = get_settings()
    if args.mode == "tools":
        if args.provider == "fake":
            provider, provider_name, model = OracleToolsProvider(cases), "fake", "oracle-tools"
        else:
            provider = build_ai_provider(settings)
            provider_name, model = settings.ai_provider, settings.ollama_chat_model
        summary = evaluate_tools(cases, provider=provider, provider_name=provider_name, model=model)
    else:
        if args.provider == "fake":
            provider, provider_name, model = OracleProvider(cases), "fake", "oracle"
        else:
            provider = build_router_provider(settings)
            provider_name, model = settings.agent_router_provider, settings.agent_router_model
        summary = evaluate(
            cases, provider=provider, provider_name=provider_name, model=model, mode=args.mode
        )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print_text(summary)
    return 1 if args.check and not summary["gate"]["passed"] else 0


if __name__ == "__main__":
    sys.exit(main())
