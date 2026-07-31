"""Avalia casos versionados de intenção sem chamar LLM.

Uso no container:
    python /app/scripts/evaluate_intents.py

Por padrão, desliga embeddings e não chama o classificador LLM. O resultado
mostra quando o LLM seria necessário para desempate/baixa confiança.
"""

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.agent_runtime.intent_classifier import classify_intent_decision
from app.agent_runtime.intents import AgentIntent
from app.core.config import get_settings

DEFAULT_CASES_PATH = Path("/app/evaluations/intent_cases_50.json")


@dataclass(frozen=True)
class EvalCase:
    id: str
    group: str
    message: str
    expected_intents: tuple[AgentIntent, ...]
    min_score: float | None = None


@dataclass(frozen=True)
class EvalResult:
    case: EvalCase
    actual_intent: AgentIntent
    source: str
    score: float
    margin: float
    passed: bool
    llm_would_be_called: bool
    candidate_count: int
    candidates: tuple[dict[str, Any], ...]


def _load_cases(path: Path) -> list[EvalCase]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise RuntimeError("Arquivo de avaliação precisa conter uma lista JSON.")
    return [_parse_case(item, index=index) for index, item in enumerate(payload, start=1)]


def _parse_case(item: Any, *, index: int) -> EvalCase:
    if not isinstance(item, dict):
        raise RuntimeError(f"Caso #{index} precisa ser um objeto JSON.")

    raw_expected = item.get("expected_intents", item.get("expected_intent"))
    if isinstance(raw_expected, str):
        expected = (AgentIntent(raw_expected),)
    elif isinstance(raw_expected, list) and raw_expected:
        expected = tuple(AgentIntent(value) for value in raw_expected)
    else:
        raise RuntimeError(f"Caso #{index} precisa de expected_intent.")

    min_score = item.get("min_score")
    if min_score is not None and not isinstance(min_score, int | float):
        raise RuntimeError(f"Caso #{index} possui min_score inválido.")

    return EvalCase(
        id=str(item.get("id") or f"case_{index:03d}"),
        group=str(item.get("group") or "ungrouped"),
        message=str(item["message"]),
        expected_intents=expected,
        min_score=float(min_score) if min_score is not None else None,
    )


def _evaluate(cases: list[EvalCase]) -> list[EvalResult]:
    results: list[EvalResult] = []
    for case in cases:
        decision = classify_intent_decision(case.message, allow_llm=False)
        expected_match = decision.intent in case.expected_intents
        score_match = case.min_score is None or decision.score >= case.min_score
        results.append(
            EvalResult(
                case=case,
                actual_intent=decision.intent,
                source=decision.source,
                score=decision.score,
                margin=decision.margin,
                passed=expected_match and score_match,
                llm_would_be_called=decision.llm_would_be_called,
                candidate_count=len(decision.candidates),
                candidates=tuple(
                    {
                        "intent": candidate.intent.value,
                        "source": candidate.source,
                        "score": candidate.score,
                        "raw_score": candidate.raw_score,
                        "margin": candidate.margin,
                    }
                    for candidate in decision.candidates
                ),
            )
        )
    return results


def _print_report(
    results: list[EvalResult],
    *,
    only_failures: bool,
    show_candidates: bool,
) -> None:
    total = len(results)
    passed = sum(result.passed for result in results)
    failed = total - passed
    llm_count = sum(result.llm_would_be_called for result in results)
    pass_rate = (passed / total * 100) if total else 0
    llm_rate = (llm_count / total * 100) if total else 0

    print("Intent Evaluation")
    print(f"- total: {total}")
    print(f"- passou: {passed}")
    print(f"- falhou: {failed}")
    print(f"- taxa de sucesso: {pass_rate:.1f}%")
    print(f"- LLM seria necessário: {llm_count} ({llm_rate:.1f}%)")
    print()

    by_group: dict[str, list[EvalResult]] = defaultdict(list)
    for result in results:
        by_group[result.case.group].append(result)
    print("Por grupo")
    for group, group_results in sorted(by_group.items()):
        group_passed = sum(result.passed for result in group_results)
        group_total = len(group_results)
        group_llm = sum(result.llm_would_be_called for result in group_results)
        print(
            f"- {group}: {group_passed}/{group_total} "
            f"passaram, LLM seria necessário em {group_llm}"
        )
    print()

    print("Fontes finais")
    for source, count in sorted(Counter(result.source for result in results).items()):
        print(f"- {source}: {count}")
    print()

    rows = [result for result in results if (not only_failures or not result.passed)]
    if not rows:
        print("Nenhuma falha para detalhar.")
        return

    print("Detalhes")
    for result in rows:
        expected = "|".join(intent.value for intent in result.case.expected_intents)
        status = "PASS" if result.passed else "FAIL"
        llm = "sim" if result.llm_would_be_called else "não"
        print(
            f"[{status}] {result.case.id} ({result.case.group})\n"
            f"  mensagem: {result.case.message}\n"
            f"  esperado: {expected}\n"
            f"  obtido: {result.actual_intent.value} via {result.source}\n"
            f"  score={result.score:.3f} margin={result.margin:.3f} "
            f"candidatos={result.candidate_count} llm_seria_usado={llm}"
        )
        if show_candidates:
            print("  ranking de candidatos:")
            if not result.candidates:
                print("    - nenhum candidato")
            for candidate in result.candidates:
                raw_score = candidate["raw_score"]
                raw_label = "n/a" if raw_score is None else f"{raw_score:.3f}"
                margin = candidate["margin"]
                margin_label = "n/a" if margin is None else f"{margin:.3f}"
                print(
                    f"    - {candidate['intent']} via {candidate['source']} "
                    f"score={candidate['score']:.3f} "
                    f"raw={raw_label} margin_origem={margin_label}"
                )


def _json_report(results: list[EvalResult]) -> None:
    print(
        json.dumps(
            [
                {
                    "id": result.case.id,
                    "group": result.case.group,
                    "message": result.case.message,
                    "expected_intents": [
                        intent.value for intent in result.case.expected_intents
                    ],
                    "actual_intent": result.actual_intent.value,
                    "source": result.source,
                    "score": result.score,
                    "margin": result.margin,
                    "passed": result.passed,
                    "llm_would_be_called": result.llm_would_be_called,
                    "candidate_count": result.candidate_count,
                    "candidates": result.candidates,
                }
                for result in results
            ],
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(DEFAULT_CASES_PATH))
    parser.add_argument(
        "--use-embeddings",
        action="store_true",
        help="Usa embeddings de intenção. Por padrão fica desligado para ser barato.",
    )
    parser.add_argument(
        "--only-failures",
        action="store_true",
        help="Mostra detalhes somente dos casos que falharam.",
    )
    parser.add_argument("--json", action="store_true", help="Imprime saída JSON.")
    parser.add_argument(
        "--id",
        action="append",
        default=[],
        help="Roda somente um caso pelo id. Pode ser repetido.",
    )
    parser.add_argument(
        "--group",
        action="append",
        default=[],
        help="Roda somente um grupo. Pode ser repetido.",
    )
    parser.add_argument(
        "--show-candidates",
        action="store_true",
        help="Mostra o ranking completo de candidatos e scores.",
    )
    args = parser.parse_args()

    settings = get_settings()
    settings.intent_embeddings_enabled = args.use_embeddings
    settings.intent_classifier_enabled = True

    cases = _load_cases(Path(args.cases))
    if args.id:
        selected_ids = set(args.id)
        cases = [case for case in cases if case.id in selected_ids]
    if args.group:
        selected_groups = set(args.group)
        cases = [case for case in cases if case.group in selected_groups]
    if not cases:
        raise RuntimeError("Nenhum caso encontrado para os filtros informados.")

    results = _evaluate(cases)
    if args.json:
        _json_report(results)
    else:
        _print_report(
            results,
            only_failures=args.only_failures,
            show_candidates=args.show_candidates,
        )

    if any(not result.passed for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
