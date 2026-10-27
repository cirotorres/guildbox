"""Script de avaliação do roteador (spec 0008 §6, CA-13), sem modelo real."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.ai.provider import AICompletion, AICompletionUsage, AIProviderError

pytestmark = pytest.mark.no_db

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/evaluate_router.py"


def _module():
    spec = importlib.util.spec_from_file_location("evaluate_router", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_script_reports_accuracy_latency_and_fallback_with_fake_provider(capsys) -> None:
    module = _module()

    exit_code = module.main(["--provider", "fake", "--json"])

    report = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert report["total"] == 87
    assert report["accuracy"] == 1.0
    assert report["converted_accuracy"] == 1.0
    assert report["state_accuracy"] == 1.0
    assert report["fallback_rate"] == 0.0
    assert {"p50_ms", "p95_ms", "provider", "model", "mode", "groups"} <= set(report)
    assert report["groups"]["human_offer"]["total"] == 10
    assert report["gate"]["passed"] is True


def test_script_counts_fallback_and_errors_and_filters(capsys) -> None:
    module = _module()
    cases = module.load_cases(group="human_offer")

    class Broken:
        def chat(self, messages, *, response_format=None):
            if messages[-1].content == "pode sim":
                raise AIProviderError("fora do ar")
            return AICompletion(
                content=json.dumps({"route": "answer", "confidence": 0.9}),
                provider="fake", model="broken", usage=AICompletionUsage(),
            )

    report = module.evaluate(cases, provider=Broken(), provider_name="fake", model="broken")

    assert report["total"] == 10
    assert report["fallback_rate"] == pytest.approx(0.1)
    assert report["accuracy"] == pytest.approx(0.1)  # só offer_007 é "answer"
    failures = {item["id"]: item for item in report["failures"]}
    assert failures["offer_001"]["error_code"] == "provider_error"
    assert failures["offer_004"]["got"]["route"] == "answer"
    assert report["gate"]["passed"] is False

    assert module.main(["--provider", "fake", "--id", "offer_001", "--json"]) == 0
    single = json.loads(capsys.readouterr().out)
    assert single["total"] == 1
    assert module.main(["--provider", "fake", "--json", "--check"]) == 0
