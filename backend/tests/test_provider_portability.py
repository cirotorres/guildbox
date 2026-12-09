"""Portabilidade de provedores e isolamento de credenciais (spec 0010, T02).

Nenhum teste sai para a rede: tudo usa `httpx.MockTransport`.
"""

import json

import httpx
import pytest

from app.ai.provider import AIProviderError, ChatMessage, OllamaProvider

pytestmark = pytest.mark.no_db

CLOUD_KEY = "cloud-secret-key-0010"


def _ok_embed(seen: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    return handler


def _ok_chat(seen: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"model": "llama3.2:3b", "message": {"content": "ok"}})

    return handler


@pytest.mark.parametrize(
    "base_url",
    ["http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434"],
)
def test_local_ollama_without_key_is_allowed_and_sends_no_authorization(base_url) -> None:
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key="",
        base_url=base_url,
        chat_model="llama3.2:3b",
        embedding_model="embeddinggemma",
        transport=httpx.MockTransport(_ok_chat(seen)),
    )

    result = provider.chat([ChatMessage("user", "oi")])

    assert result.content == "ok"
    assert result.model == "llama3.2:3b"
    assert "authorization" not in {name.lower() for name in seen[0].headers}


def test_self_hosted_ollama_without_key_keeps_working() -> None:
    """Compose usa `http://ollama:11434` sem chave; continua permitido."""
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key="",
        base_url="http://ollama:11434",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(_ok_embed(seen)),
    )

    assert provider.embed("x") == [[0.1, 0.2]]
    assert "authorization" not in {name.lower() for name in seen[0].headers}


def test_known_cloud_endpoint_still_requires_key() -> None:
    with pytest.raises(ValueError, match="OLLAMA_API_KEY"):
        OllamaProvider(
            api_key="", base_url="https://ollama.com", chat_model="m", embedding_model="e"
        )


def test_remote_endpoint_with_key_sends_bearer_only_to_that_endpoint() -> None:
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key=CLOUD_KEY,
        base_url="https://ollama.com",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(_ok_chat(seen)),
    )

    provider.chat([ChatMessage("user", "oi")])

    assert seen[0].url.host == "ollama.com"
    assert seen[0].headers["Authorization"] == f"Bearer {CLOUD_KEY}"


@pytest.mark.parametrize("base_url", ["http://127.0.0.1:11434", "http://localhost:11434"])
def test_cloud_key_is_never_sent_to_loopback(base_url) -> None:
    with pytest.raises(ValueError, match="local") as caught:
        OllamaProvider(api_key=CLOUD_KEY, base_url=base_url, chat_model="m", embedding_model="e")
    assert CLOUD_KEY not in str(caught.value)


def test_chat_key_is_not_inherited_by_a_different_embedding_host() -> None:
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key=CLOUD_KEY,
        base_url="https://ollama.com",
        chat_model="m",
        embedding_model="e",
        embedding_base_url="http://ollama:11434",
        transport=httpx.MockTransport(_ok_embed(seen)),
    )

    provider.embed("x")

    assert seen[0].url.host == "ollama"
    assert "authorization" not in {name.lower() for name in seen[0].headers}


def test_chat_key_is_inherited_by_embeddings_on_the_same_endpoint() -> None:
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key=CLOUD_KEY,
        base_url="https://ollama.com",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(_ok_embed(seen)),
    )

    provider.embed("x")

    assert seen[0].headers["Authorization"] == f"Bearer {CLOUD_KEY}"


@pytest.mark.parametrize(
    "base_url",
    [
        "ftp://127.0.0.1:11434",
        "file:///tmp/socket",
        "http://user:pass@ollama.example",
        "http://127.0.0.1:11434?token=abc",
        "127.0.0.1:11434",
        "http://",
    ],
)
def test_invalid_or_credential_bearing_urls_are_rejected(base_url) -> None:
    with pytest.raises(ValueError) as caught:
        OllamaProvider(api_key="", base_url=base_url, chat_model="m", embedding_model="e")
    assert "pass" not in str(caught.value)
    assert "abc" not in str(caught.value)


def test_offline_provider_refuses_external_endpoints() -> None:
    with pytest.raises(ValueError, match="offline"):
        OllamaProvider(
            api_key=CLOUD_KEY,
            base_url="https://ollama.com",
            chat_model="m",
            embedding_model="e",
            offline=True,
        )
    with pytest.raises(ValueError, match="offline"):
        OllamaProvider(
            api_key="",
            base_url="http://127.0.0.1:11434",
            chat_model="m",
            embedding_model="e",
            embedding_base_url="http://ollama:11434",
            offline=True,
        )


def test_offline_provider_accepts_loopback() -> None:
    seen: list[httpx.Request] = []
    provider = OllamaProvider(
        api_key="",
        base_url="http://127.0.0.1:11434",
        chat_model="m",
        embedding_model="e",
        offline=True,
        transport=httpx.MockTransport(_ok_embed(seen)),
    )
    assert provider.embed("x") == [[0.1, 0.2]]


def test_client_ignores_environment_proxies_and_redirects(monkeypatch) -> None:
    """Variáveis HTTP(S)_PROXY do host não desviam a chamada; redirect não é seguido."""
    captured: dict = {}
    real_client = httpx.Client

    def spy(*args, **kwargs):
        captured.update(kwargs)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", spy)
    seen: list[httpx.Request] = []

    def redirect(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(307, headers={"Location": "https://evil.example/api/chat"})

    provider = OllamaProvider(
        api_key="",
        base_url="http://127.0.0.1:11434",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(redirect),
    )

    with pytest.raises(AIProviderError):
        provider.chat([ChatMessage("user", "oi")])

    assert captured["trust_env"] is False
    assert captured.get("follow_redirects", False) is False
    assert [request.url.host for request in seen] == ["127.0.0.1"]


def test_http_errors_are_normalized_without_leaking_the_key() -> None:
    def unauthorized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"bad token {request.headers.get('Authorization')}")

    provider = OllamaProvider(
        api_key=CLOUD_KEY,
        base_url="https://ollama.com",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(unauthorized),
    )

    with pytest.raises(AIProviderError) as caught:
        provider.chat([ChatMessage("user", "oi")])
    assert "401" in str(caught.value)
    assert CLOUD_KEY not in str(caught.value)
    assert CLOUD_KEY not in repr(provider)


def test_timeout_is_normalized() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    provider = OllamaProvider(
        api_key="",
        base_url="http://127.0.0.1:11434",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(slow),
    )
    with pytest.raises(AIProviderError):
        provider.embed("x")


@pytest.mark.parametrize(
    "vector",
    [[float("nan"), 0.1], [float("inf"), 0.1], [], ["0.1", 0.2], [True, 0.2]],
)
def test_embeddings_must_be_finite_numeric_vectors(vector) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        body = json.dumps({"embeddings": [vector]}, allow_nan=True)
        return httpx.Response(200, content=body, headers={"content-type": "application/json"})

    provider = OllamaProvider(
        api_key="",
        base_url="http://127.0.0.1:11434",
        chat_model="m",
        embedding_model="e",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(AIProviderError):
        provider.embed("x")
