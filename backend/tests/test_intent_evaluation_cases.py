"""Garante que o arquivo versionado de avaliação de intenção continua passando."""

import json
from pathlib import Path

import pytest

from app.agent_runtime.intent_classifier import classify_intent_decision
from app.agent_runtime.intents import AgentIntent
from app.agent_runtime.intent_embeddings import clear_intent_embedding_cache
from app.core.config import get_settings

CASES_PATH = Path(__file__).resolve().parents[1] / "evaluations" / "intent_cases_50.json"


@pytest.mark.parametrize("case", json.loads(CASES_PATH.read_text(encoding="utf-8")))
def test_intent_evaluation_case(case, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "intent_embeddings_enabled", False)
    monkeypatch.setattr(settings, "intent_classifier_enabled", True)
    clear_intent_embedding_cache()

    expected = case.get("expected_intents", case.get("expected_intent"))
    expected_values = [expected] if isinstance(expected, str) else expected
    expected_intents = {AgentIntent(value) for value in expected_values}

    decision = classify_intent_decision(case["message"], allow_llm=False)

    assert decision.intent in expected_intents
