"""Arquitetura sem roteador determinístico (spec 0009 §2, CA-6, CA-7)."""

import importlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import Settings

pytestmark = pytest.mark.no_db

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def _absent(module: str) -> bool:
    return importlib.util.find_spec(module) is None


@pytest.mark.parametrize(
    "module",
    [
        "app.agent_runtime.intent_embeddings",
        "app.agent_runtime.intent_classifier",
        "app.agent_runtime.intents",
        "app.agent_runtime.human_offer",
        "app.ai.instant_responses",
    ],
)
def test_intent_modules_absent(module: str) -> None:
    assert _absent(module)


@pytest.mark.parametrize(
    "module",
    [
        f"app.scheduling.{name}"
        for name in (
            "policy",
            "parser",
            "extractor",
            "resolver",
            "conversation",
            "responses",
            "drafts",
            "confirmation",
            "core",
            "types",
        )
    ],
)
def test_scheduling_v1_absent(module: str) -> None:
    assert _absent(module)


@pytest.mark.parametrize(
    ("module", "symbols"),
    [
        (
            "app.agent_runtime.scheduling",
            [
                "AppointmentCapability",
                "appointment_capability_for_settings",
                "_is_catalog_question",
                "_is_available_days_question",
                "_is_real_appointment_cancel_request",
                "_is_appointment_status_request",
                "_augment_memory_from_message",
                "_format_service_price",
            ],
        ),
        (
            "app.ai.retrieval",
            [
                "_scheduling_faq_boost",
                "_expand_query_tokens",
                "looks_like_scheduling_info_query",
                "_price_catalog_boost",
                "looks_like_price_query",
                "_institutional_boost",
            ],
        ),
        (
            "app.conversations.pipeline",
            ["_confirms_human_offer", "_declines_human_offer", "_clean_short_reply"],
        ),
        (
            "app.ai.provider",
            ["build_intent_provider", "build_appointment_extractor_provider"],
        ),
        ("app.ai.engine", ["_direct_faq_answer", "_catalog_price_line", "_excerpt_field"]),
        ("app.ai.context_builder", ["build_agent_context", "build_playground_context"]),
        ("app.knowledge.models", ["KnowledgeOnboardingTemplate"]),
        # R2-F3: interpretação regex da 0006 sai; catálogo só pelo payload do planner.
        ("app.knowledge.catalog_lookup", ["query_from_message", "_PRICE_TERMS"]),
        ("app.agent_runtime.runtime", ["_catalog_query"]),
    ],
)
def test_retrieval_and_pipeline_heuristics_absent(module: str, symbols: list[str]) -> None:
    loaded = importlib.import_module(module)
    assert [symbol for symbol in symbols if hasattr(loaded, symbol)] == []


def test_provider_has_only_chat() -> None:
    from app.ai.provider import AIProvider, OllamaProvider

    assert not hasattr(AIProvider, "complete")
    assert not hasattr(OllamaProvider, "complete")
    assert not hasattr(OllamaProvider, "_CHAT_SYSTEM_MESSAGE")


def test_turn_context_has_planner_and_no_intent() -> None:
    from app.agent_runtime.capabilities import AgentTurnContext

    fields = AgentTurnContext.__dataclass_fields__
    assert "planner" in fields
    assert "intent" not in fields


REMOVED_SETTINGS_PREFIXES = ("intent_", "appointment_extractor_")
REMOVED_ENV_PREFIXES = ("INTENT_", "APPOINTMENT_EXTRACTOR_", "SCHEDULING_ENGINE_VERSION")


def test_settings_have_no_removed_fields_and_router_has_no_deterministic() -> None:
    fields = set(Settings.model_fields)

    assert [name for name in fields if name.startswith(REMOVED_SETTINGS_PREFIXES)] == []
    assert "scheduling_engine_version" not in fields
    assert set(Settings.model_fields["agent_router"].annotation.__args__) == {"llm", "tools"}
    assert Settings.model_fields["agent_router"].default == "llm"
    assert Settings.model_fields["agent_router_max_tool_rounds"].default == 2


def test_env_example_has_no_removed_variables() -> None:
    lines = (BACKEND / ".env.example").read_text().splitlines()
    variables = [
        line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")
    ]

    assert [name for name in variables if name.startswith(REMOVED_ENV_PREFIXES)] == []
    assert "AGENT_ROUTER" in variables
    assert "AGENT_ROUTER_MAX_TOOL_ROUNDS" in variables


def test_settings_ignore_removed_vars() -> None:
    """Variável removida esquecida no ambiente não quebra a aplicação (extra=ignore)."""
    code = (
        "from app.core.config import Settings; "
        "s = Settings(_env_file=None); "
        "assert not hasattr(s, 'intent_classifier_enabled'); print('ok')"
    )
    env = {
        **os.environ,
        "INTENT_CLASSIFIER_ENABLED": "true",
        "SCHEDULING_ENGINE_VERSION": "v1",
        "APPOINTMENT_EXTRACTOR_ENABLED": "true",
    }
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


def test_intent_evaluation_artifacts_absent() -> None:
    assert not (BACKEND / "evaluations/intent_cases_50.json").exists()
    assert not (BACKEND / "scripts/evaluate_intents.py").exists()
    assert (BACKEND / "evaluations/router_cases.json").exists()
    makefile = (ROOT / "Makefile").read_text()
    assert "local-eval-intents" not in makefile
    assert "local-eval-router" in makefile


def test_no_catalog_message_interpretation_left_in_code() -> None:
    offenders = [
        str(path.relative_to(BACKEND))
        for folder in ("app", "scripts")
        for path in (BACKEND / folder).rglob("*.py")
        if "query_from_message" in path.read_text()
    ]
    assert offenders == []
