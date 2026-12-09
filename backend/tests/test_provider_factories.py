"""Factories independentes por função e perfil offline (spec 0010, T03).

Matriz de configuração sem rede: chat, planner (router), Scheduling Agent V2 e
embeddings resolvem URL/modelo/chave por função, sem herança insegura.
"""

import httpx
import pytest
from pydantic import ValidationError

from app.ai.provider import (
    build_ai_provider,
    build_embedding_provider,
    build_router_provider,
    build_scheduling_agent_v2_provider,
)
from app.core.config import Settings

pytestmark = pytest.mark.no_db

CLOUD_KEY = "cloud-secret-key-0010"
LOCAL = "http://127.0.0.1:11434"

BASE = {
    "_env_file": None,
    "database_url": "postgresql+psycopg://guildbox@/guildbox?host=/tmp/pgsock",
    "redis_url": "unix:///tmp/redis.sock?db=0",
    "upstash_redis_url": "",
    "jwt_secret_key": "synthetic",
    "ai_provider": "ollama",
    "ollama_api_key": "",
    "ollama_base_url": LOCAL,
    "ollama_chat_model": "llama3.2:3b",
    "ollama_embedding_base_url": LOCAL,
    "ollama_embedding_api_key": "",
    "ollama_embedding_model": "embeddinggemma",
    "agent_router_base_url": "",
    "agent_router_api_key": "",
    "agent_router_model": "llama3.2:3b",
    "scheduling_agent_v2_base_url": "",
    "scheduling_agent_v2_api_key": "",
    "scheduling_agent_v2_model": "llama3.2:3b",
    "channel_delivery_mode": "disabled",
    "zernio_api_key": "",
    "zernio_send_enabled": False,
    "resend_api_key": "",
    "s3_endpoint_url": "",
}


def make(**overrides) -> Settings:
    return Settings(**{**BASE, **overrides})


def _auth(provider, *, embed: bool = False) -> tuple[str | None, str]:
    """Header Authorization efetivamente enviado (capturado num MockTransport)."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/api/embed"):
            return httpx.Response(200, json={"embeddings": [[0.5] * 3]})
        return httpx.Response(200, json={"message": {"content": "ok"}})

    provider.transport = httpx.MockTransport(handler)
    if embed:
        provider.embed("x")
    else:
        from app.ai.provider import ChatMessage

        provider.chat([ChatMessage("user", "x")])
    return seen[0].headers.get("Authorization"), str(seen[0].url)


def test_all_four_functions_work_fully_local_without_any_key() -> None:
    settings = make()
    for build in (build_ai_provider, build_router_provider, build_scheduling_agent_v2_provider):
        auth, url = _auth(build(settings))
        assert auth is None
        assert url == f"{LOCAL}/api/chat"
    auth, url = _auth(build_embedding_provider(settings), embed=True)
    assert auth is None
    assert url == f"{LOCAL}/api/embed"


def test_embeddings_do_not_depend_on_the_chat_provider() -> None:
    settings = make(ai_provider="openai", ollama_base_url="https://ollama.com", ollama_api_key="")

    with pytest.raises(ValueError):
        build_ai_provider(settings)
    provider = build_embedding_provider(settings)

    assert provider.embedding_model == "embeddinggemma"
    assert _auth(provider, embed=True) == (None, f"{LOCAL}/api/embed")


def test_embeddings_never_receive_the_chat_cloud_key() -> None:
    settings = make(ollama_base_url="https://ollama.com", ollama_api_key=CLOUD_KEY)

    assert _auth(build_embedding_provider(settings), embed=True) == (None, f"{LOCAL}/api/embed")


def test_mixed_cloud_chat_with_local_router_scheduling_and_embeddings() -> None:
    settings = make(
        ollama_base_url="https://ollama.com",
        ollama_api_key=CLOUD_KEY,
        ollama_chat_model="gpt-oss:120b",
        agent_router_base_url=LOCAL,
        scheduling_agent_v2_base_url="http://localhost:11434",
    )

    assert _auth(build_ai_provider(settings)) == (
        f"Bearer {CLOUD_KEY}", "https://ollama.com/api/chat"
    )
    assert _auth(build_router_provider(settings)) == (None, f"{LOCAL}/api/chat")
    assert _auth(build_scheduling_agent_v2_provider(settings)) == (
        None, "http://localhost:11434/api/chat"
    )
    assert _auth(build_embedding_provider(settings), embed=True) == (None, f"{LOCAL}/api/embed")


def test_dedicated_remote_router_needs_its_own_key_and_never_inherits_the_main_one() -> None:
    no_key = make(
        ollama_base_url="https://ollama.com",
        ollama_api_key=CLOUD_KEY,
        agent_router_base_url="https://router.example",
    )
    own_key = make(
        ollama_base_url="https://ollama.com",
        ollama_api_key=CLOUD_KEY,
        agent_router_base_url="https://router.example",
        agent_router_api_key="router-key",
    )

    assert _auth(build_router_provider(no_key)) == (None, "https://router.example/api/chat")
    assert _auth(build_router_provider(own_key)) == (
        "Bearer router-key", "https://router.example/api/chat"
    )


def test_router_and_scheduling_inherit_key_only_for_the_same_endpoint() -> None:
    inherit = make(ollama_base_url="https://ollama.com", ollama_api_key=CLOUD_KEY)
    same_url = make(
        ollama_base_url="https://ollama.com",
        ollama_api_key=CLOUD_KEY,
        scheduling_agent_v2_base_url="https://ollama.com/",
    )

    expected = (f"Bearer {CLOUD_KEY}", "https://ollama.com/api/chat")
    assert _auth(build_router_provider(inherit)) == expected
    assert _auth(build_scheduling_agent_v2_provider(inherit)) == expected
    assert _auth(build_scheduling_agent_v2_provider(same_url)) == expected


def test_unknown_providers_fail_per_function() -> None:
    with pytest.raises(ValueError, match="Provedor"):
        build_embedding_provider(make(embedding_provider="nope"))
    with pytest.raises(ValueError, match="roteador"):
        build_router_provider(make(agent_router_provider="nope"))
    with pytest.raises(ValueError, match="Scheduling"):
        build_scheduling_agent_v2_provider(make(scheduling_agent_v2_provider="nope"))


# --- Perfil offline -------------------------------------------------------------------------


def test_offline_profile_accepts_a_fully_local_configuration() -> None:
    settings = make(network_profile="offline", redis_url="redis://127.0.0.1:6379/0")
    assert settings.network_profile == "offline"
    for build in (build_ai_provider, build_router_provider, build_scheduling_agent_v2_provider):
        assert build(settings).offline is True
    assert build_embedding_provider(settings).offline is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"ollama_base_url": "https://ollama.com", "ollama_api_key": CLOUD_KEY},
        {"ollama_embedding_base_url": "http://ollama:11434"},
        {"agent_router_base_url": "https://router.example", "agent_router_api_key": "k"},
        {"scheduling_agent_v2_base_url": "http://10.0.0.5:11434"},
        {"database_url": "postgresql+psycopg://u:p@db.example.com/guildbox"},
        {"database_url": "postgresql+psycopg://u@/guildbox?host=db.example.com"},
        {"redis_url": "redis://cache.example.com:6379/0"},
        {"upstash_redis_url": "rediss://default:x@up.example.io:6379"},
        {"s3_endpoint_url": "https://r2.example.com"},
        {"document_storage_backend": "s3"},
        {"channel_delivery_mode": "zernio_auto"},
        {"zernio_send_enabled": True},
        {"zernio_api_key": "zk"},
        {"resend_api_key": "re_x"},
    ],
)
def test_offline_profile_rejects_any_external_destination(overrides) -> None:
    with pytest.raises(ValidationError, match="offline"):
        make(network_profile="offline", **overrides)


def test_offline_profile_fails_closed_with_cloud_defaults() -> None:
    """Sem configurar URLs, o default (Ollama Cloud) não pode sair silenciosamente."""
    values = {key: value for key, value in BASE.items() if not key.startswith("ollama_")}
    with pytest.raises(ValidationError, match="offline"):
        Settings(**values, network_profile="offline")


def test_offline_profile_allows_simulated_channels() -> None:
    assert make(network_profile="offline", channel_delivery_mode="simulated")


def test_default_profile_keeps_previous_behaviour() -> None:
    settings = make(ollama_base_url="https://ollama.com", ollama_api_key=CLOUD_KEY)
    assert settings.network_profile == "default"
    assert build_ai_provider(settings).offline is False
