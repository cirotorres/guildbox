"""R1: isolated provider configuration and offline policy regressions."""

import pytest
from pydantic import ValidationError

from app.ai.provider import build_ai_provider, build_router_provider
from app.core.network_policy import resolve_endpoint, same_endpoint
from tests.test_provider_factories import CLOUD_KEY, LOCAL, _auth, make

pytestmark = pytest.mark.no_db


def test_chat_does_not_validate_unused_embedding_endpoint():
    settings = make(
        ollama_embedding_base_url="https://ollama.com",
        ollama_embedding_api_key="",
    )
    assert _auth(build_ai_provider(settings)) == (None, f"{LOCAL}/api/chat")


def test_dedicated_key_applies_when_url_is_inherited():
    settings = make(
        ollama_base_url="https://ollama.com",
        ollama_api_key=CLOUD_KEY,
        agent_router_api_key="dedicated-key",
    )
    assert _auth(build_router_provider(settings)) == (
        "Bearer dedicated-key", "https://ollama.com/api/chat"
    )


def test_endpoint_comparison_preserves_case_sensitive_path():
    assert not same_endpoint("https://api.example/v1/A", "https://api.example/v1/a")
    assert same_endpoint("https://API.example/v1/A/", "https://api.example/v1/A")


@pytest.mark.parametrize("host", ["ollama.com", "api.openai.com", "gateway.example"])
def test_bearer_credentials_require_https(host):
    with pytest.raises(ValueError, match="https"):
        resolve_endpoint(
            f"http://{host}", "synthetic-key",
            setting_name="URL", key_setting_name="KEY",
        )


@pytest.mark.parametrize("query", [
    "hostaddr=203.0.113.10", "service=synthetic",
    "host=/tmp/pgsock&hostaddr=203.0.113.10",
])
def test_offline_database_rejects_hidden_connection_overrides(query):
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        make(network_profile="offline", database_url=f"postgresql+psycopg://u@/db?{query}")


def test_embedding_identity_distinguishes_different_endpoints_and_revisions():
    first = make(ollama_embedding_base_url="https://embed-a.example")
    second = make(ollama_embedding_base_url="https://embed-b.example")
    assert first.embedding_space != second.embedding_space
    first = make(
        embedding_provider="openai_compatible",
        openai_compatible_embedding_base_url="https://embed-a.example/v1",
        openai_compatible_embedding_model="same-model",
    )
    second = make(
        embedding_provider="openai_compatible",
        openai_compatible_embedding_base_url="https://embed-b.example/v1",
        openai_compatible_embedding_model="same-model",
    )
    assert first.embedding_space != second.embedding_space
    assert make(embedding_space_revision="v2").embedding_space != make().embedding_space
