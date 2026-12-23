"""A suíte não depende do `.env` local nem acessa provedores externos."""

import time

import pytest

from app.ai import retrieval
from app.ai.provider import (
    AIProviderError,
    ChatMessage,
    build_ai_provider,
    build_embedding_provider,
)
from app.core.config import get_settings
from app.documents import indexing
from app.knowledge import structured_indexing


@pytest.mark.no_db
def test_unmocked_provider_call_fails_fast() -> None:
    started = time.monotonic()
    with pytest.raises(AIProviderError):
        build_ai_provider().chat([ChatMessage("user", "x")])
    assert time.monotonic() - started < 1.0


@pytest.mark.no_db
def test_unmocked_embedding_call_fails_fast() -> None:
    started = time.monotonic()
    with pytest.raises(AIProviderError):
        build_embedding_provider().embed("x")
    assert time.monotonic() - started < 1.0


@pytest.mark.no_db
def test_routing_and_provider_settings_are_pinned_for_tests() -> None:
    settings = get_settings()

    assert settings.ollama_base_url == "https://ollama.test"
    assert settings.ollama_embedding_base_url == "https://ollama.test"
    assert settings.agent_router == "llm"
    assert settings.agent_router_base_url == ""
    assert settings.agent_router_api_key == ""
    assert settings.agent_router_think == ""
    assert settings.channel_delivery_mode == "disabled"
    assert settings.plan_limits_enabled is False
    assert settings.zernio_send_enabled is False


@pytest.mark.no_db
def test_embedding_providers_are_deterministic_fakes_by_default() -> None:
    dimensions = get_settings().embedding_dimensions
    for module in (retrieval, structured_indexing, indexing):
        first = module.get_embedding_provider().embed(["corte de cabelo", "barba"])
        second = module.get_embedding_provider().embed("corte de cabelo")

        assert len(first) == 2
        assert all(len(vector) == dimensions for vector in first)
        assert first[0] == second[0]
        assert first[0] != first[1]


@pytest.mark.no_db
@pytest.mark.real_embedding_contract
def test_real_embedding_contract_marker_keeps_failing_provider() -> None:
    with pytest.raises(AIProviderError):
        retrieval.get_embedding_provider().embed("x")


@pytest.mark.no_db
def test_every_router_setting_is_pinned_to_the_class_default() -> None:
    """R2-F1: `AGENT_ROUTER_*` do `.env` (ex.: modelo medido em dev) não muda a suíte."""
    from app.core.config import Settings
    from tests.conftest import PINNED_TEST_ENVIRONMENT

    router_defaults = {
        name: field.default
        for name, field in Settings.model_fields.items()
        if name.startswith("agent_router")
    }
    settings = get_settings()

    assert "agent_router_model" in router_defaults
    for name, default in router_defaults.items():
        assert PINNED_TEST_ENVIRONMENT.get(name.upper()) == str(default), name
        assert getattr(settings, name) == default, name
