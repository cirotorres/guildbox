import json

import httpx
import pytest

from app.ai.provider import AIProviderError, OllamaProvider


def make_provider(handler) -> OllamaProvider:
    return OllamaProvider(
        api_key="ollama-test-key",
        base_url="https://ollama.test",
        chat_model="chat-test",
        embedding_model="embed-test",
        transport=httpx.MockTransport(handler),
    )


def test_ollama_embed_preserves_order_and_uses_bearer_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        assert request.headers["Authorization"] == "Bearer ollama-test-key"
        assert json.loads(request.content) == {
            "model": "embed-test",
            "input": ["primeiro", "segundo"],
        }
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})

    result = make_provider(handler).embed(["primeiro", "segundo"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]


def test_ollama_complete_disables_streaming() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["stream"] is False
        assert payload["messages"] == [
            {
                "role": "system",
                "content": (
                    "Você é o modelo de resposta do GuildBox. Siga estritamente "
                    "as regras do contexto enviado pelo usuário, use apenas os "
                    "fatos fornecidos ali e devolva somente a resposta final ao "
                    "cliente."
                ),
            },
            {"role": "user", "content": "teste"},
        ]
        return httpx.Response(
            200,
            json={
                "model": "chat-resolved",
                "message": {"content": "funcionando"},
                "prompt_eval_count": 12,
                "eval_count": 7,
                "total_duration": 900,
                "load_duration": 100,
                "prompt_eval_duration": 300,
                "eval_duration": 500,
            },
        )

    result = make_provider(handler).complete("teste")
    assert result.content == "funcionando"
    assert result.provider == "ollama"
    assert result.model == "chat-resolved"
    assert result.usage.input_tokens == 12
    assert result.usage.output_tokens == 7
    assert result.usage.total_tokens == 19
    assert result.usage.total_duration_ns == 900


def test_ollama_rejects_inconsistent_embedding_dimensions() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [[0.1], [0.2, 0.3]]})

    with pytest.raises(AIProviderError, match="dimensões diferentes"):
        make_provider(handler).embed(["primeiro", "segundo"])


def test_ollama_does_not_accept_missing_dedicated_key() -> None:
    with pytest.raises(ValueError, match="OLLAMA_API_KEY"):
        OllamaProvider(
            api_key="",
            base_url="https://ollama.com",
            chat_model="chat-test",
            embedding_model="embed-test",
        )


def test_ollama_can_use_local_embedding_endpoint_without_cloud_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "http://ollama-local:11434/api/embed"
        assert "Authorization" not in request.headers
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    provider = OllamaProvider(
        api_key="cloud-key",
        base_url="https://ollama.com",
        chat_model="chat-test",
        embedding_base_url="http://ollama-local:11434",
        embedding_api_key="",
        embedding_model="embed-test",
        transport=httpx.MockTransport(handler),
    )

    assert provider.embed("teste") == [[0.1, 0.2]]


def test_chat_sends_messages_in_order_and_format_only_when_requested() -> None:
    from app.ai.provider import ChatMessage

    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    provider = make_provider(handler)
    messages = [
        ChatMessage("system", "regras"),
        ChatMessage("user", "oi"),
        ChatMessage("assistant", "olá"),
        ChatMessage("user", "quanto custa?"),
    ]
    schema = {"type": "object", "properties": {"route": {"type": "string"}}}

    assert provider.chat(messages).content == "ok"
    provider.chat(messages, response_format=schema)

    expected = [
        {"role": "system", "content": "regras"},
        {"role": "user", "content": "oi"},
        {"role": "assistant", "content": "olá"},
        {"role": "user", "content": "quanto custa?"},
    ]
    assert payloads[0]["messages"] == expected
    assert payloads[0]["stream"] is False
    assert "format" not in payloads[0]
    assert payloads[1]["messages"] == expected
    assert payloads[1]["format"] == schema


def test_chat_empty_content_raises() -> None:
    from app.ai.provider import ChatMessage

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "  "}})

    with pytest.raises(AIProviderError):
        make_provider(handler).chat([ChatMessage("user", "oi")])


def test_build_router_provider_uses_router_settings_with_fallback_to_ollama_defaults() -> None:
    from app.ai.provider import build_router_provider
    from app.core.config import Settings

    defaults = Settings(
        _env_file=None,
        ollama_api_key="main-key",
        ollama_base_url="https://main.test",
        agent_router_model="router-small",
        agent_router_timeout_seconds=3,
    )
    dedicated = Settings(
        _env_file=None,
        ollama_api_key="main-key",
        ollama_base_url="https://main.test",
        agent_router_base_url="https://router.test",
        agent_router_api_key="router-key",
    )

    shared = build_router_provider(defaults)
    own = build_router_provider(dedicated)

    assert (shared.base_url, shared.api_key, shared.chat_model, shared.timeout_seconds) == (
        "https://main.test", "main-key", "router-small", 3
    )
    assert (own.base_url, own.api_key, own.chat_model) == (
        "https://router.test", "router-key", "qwen3.5:4b"
    )
    assert defaults.agent_router == "deterministic"
    assert defaults.agent_router_min_confidence == 0.55
    assert defaults.agent_router_history_messages == 6
    with pytest.raises(ValueError):
        build_router_provider(Settings(_env_file=None, agent_router_provider="openai"))


def test_chat_sends_think_only_when_configured() -> None:
    from app.ai.provider import ChatMessage, build_router_provider
    from app.core.config import Settings

    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    plain = make_provider(handler)
    reasoning = OllamaProvider(
        api_key="k", base_url="https://ollama.test", chat_model="m", embedding_model="e",
        think="low", transport=httpx.MockTransport(handler),
    )
    plain.chat([ChatMessage("user", "oi")])
    reasoning.chat([ChatMessage("user", "oi")])

    assert "think" not in payloads[0]
    assert payloads[1]["think"] == "low"
    router = build_router_provider(
        Settings(_env_file=None, ollama_api_key="k", agent_router_think="low")
    )
    assert router.think == "low"
    assert build_router_provider(Settings(_env_file=None, ollama_api_key="k")).think is None


def test_chat_sends_tools_and_parses_tool_calls() -> None:
    from app.ai.provider import ChatMessage, ToolCall

    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "chat-test",
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": "lookup_catalog",
                                      "arguments": {"text": "barba", "sort": "price_asc"}}},
                        {"function": {"name": "request_human", "arguments": "{\"reason\": \"x\"}"}},
                    ],
                },
            },
        )

    tools = [{"type": "function", "function": {"name": "lookup_catalog", "parameters": {}}}]
    history = [
        ChatMessage("user", "quanto custa?"),
        ChatMessage(
            "assistant", "", tool_calls=(ToolCall("lookup_catalog", {"text": "corte"}),)
        ),
        ChatMessage("tool", '{"items": []}', tool_name="lookup_catalog"),
    ]

    result = make_provider(handler).chat(history, tools=tools)

    assert payloads[0]["tools"] == tools
    assert payloads[0]["messages"][1] == {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": "lookup_catalog", "arguments": {"text": "corte"}}}],
    }
    assert payloads[0]["messages"][2] == {
        "role": "tool", "content": '{"items": []}', "tool_name": "lookup_catalog"
    }
    assert result.content == ""
    assert result.tool_calls == [
        ToolCall("lookup_catalog", {"text": "barba", "sort": "price_asc"}),
        ToolCall("request_human", {"reason": "x"}),
    ]


def test_chat_without_tool_calls_returns_content() -> None:
    from app.ai.provider import ChatMessage

    def handler(request: httpx.Request) -> httpx.Response:
        assert "tools" not in json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "resposta"}})

    result = make_provider(handler).chat([ChatMessage("user", "oi")])

    assert result.content == "resposta"
    assert result.tool_calls == []


def test_chat_tools_unsupported_raises_specific_error() -> None:
    from app.ai.provider import AIProviderToolsUnsupportedError, ChatMessage

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "registry.ollama.ai/x does not support tools"})

    with pytest.raises(AIProviderToolsUnsupportedError):
        make_provider(handler).chat([ChatMessage("user", "oi")], tools=[{"type": "function"}])

    def other_400(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid format"})

    with pytest.raises(AIProviderError) as caught:
        make_provider(other_400).chat([ChatMessage("user", "oi")])
    assert not isinstance(caught.value, AIProviderToolsUnsupportedError)


def test_agent_router_default_is_llm() -> None:
    from pathlib import Path

    from app.core.config import Settings

    assert Settings.model_fields["agent_router"].default == "llm"
    example = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
    assert "\nAGENT_ROUTER=llm\n" in example
