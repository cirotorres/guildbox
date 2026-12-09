"""Adaptador OpenAI-compatible (spec 0010, T07 / P1) — contrato por transporte fake.

Contrato conferido na especificação OpenAPI pública da OpenAI (preparo conectado):
`POST {base}/chat/completions`, `tool_calls[].{id,type,function.{name,arguments}}`
com argumentos em texto JSON, mensagens `tool` com `tool_call_id`,
`response_format` `json_schema`/`json_object` e `POST {base}/embeddings` com
`data[].{index,embedding}`. Não valida nenhum fornecedor real.
"""

import json

import httpx
import pytest

from app.ai.provider import (
    AIProviderError,
    AIProviderToolsUnsupportedError,
    ChatMessage,
    OpenAICompatibleProvider,
    ToolCall,
    build_ai_provider,
    build_embedding_provider,
    build_router_provider,
    build_scheduling_agent_v2_provider,
)
from app.core.config import Settings

pytestmark = pytest.mark.no_db

KEY = "sk-synthetic-0010"
REMOTE = "https://llm.example.com/v1"
LOCAL = "http://127.0.0.1:8080/v1"


def provider(handler, **overrides) -> OpenAICompatibleProvider:
    values = {
        "api_key": KEY,
        "base_url": REMOTE,
        "chat_model": "chat-model",
        "embedding_model": "embed-model",
        "transport": httpx.MockTransport(handler),
    }
    values.update(overrides)
    return OpenAICompatibleProvider(**values)


def chat_response(message: dict, **extra) -> httpx.Response:
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "model": "chat-model-2026",
        "choices": [{"index": 0, "message": {"role": "assistant", **message},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 4, "total_tokens": 15},
    }
    body.update(extra)
    return httpx.Response(200, json=body)


def test_chat_maps_messages_usage_and_auth() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return chat_response({"content": "olá"})

    result = provider(handler).chat(
        [ChatMessage("system", "regras"), ChatMessage("user", "oi")]
    )

    request = seen[0]
    assert str(request.url) == f"{REMOTE}/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    payload = json.loads(request.content)
    assert payload["model"] == "chat-model"
    assert payload["stream"] is False
    assert payload["messages"] == [
        {"role": "system", "content": "regras"},
        {"role": "user", "content": "oi"},
    ]
    assert "tools" not in payload and "response_format" not in payload
    assert (result.content, result.provider, result.model) == (
        "olá", "openai_compatible", "chat-model-2026"
    )
    assert (result.usage.input_tokens, result.usage.output_tokens) == (11, 4)
    assert result.usage.total_tokens == 15
    assert result.tool_calls == []


def test_local_server_without_key_sends_no_authorization() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return chat_response({"content": "ok"})

    provider(handler, api_key="", base_url=LOCAL).chat([ChatMessage("user", "oi")])
    assert "authorization" not in {name.lower() for name in seen[0].headers}


def test_json_schema_structured_output() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return chat_response({"content": '{"route": "answer"}'})

    schema = {"type": "object", "properties": {"route": {"type": "string"}}}
    result = provider(handler).chat([ChatMessage("user", "oi")], response_format=schema)

    assert seen[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "guildbox_response", "schema": schema, "strict": False},
    }
    assert json.loads(result.content) == {"route": "answer"}


def test_json_object_capability_puts_schema_in_instruction() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return chat_response({"content": "{}"})

    schema = {"type": "object", "properties": {"route": {"type": "string"}}}
    provider(handler, structured_output="json_object").chat(
        [ChatMessage("user", "oi")], response_format=schema
    )

    assert seen[0]["response_format"] == {"type": "json_object"}
    instruction = seen[0]["messages"][0]
    assert instruction["role"] == "system"
    assert "JSON" in instruction["content"]
    assert json.dumps(schema, ensure_ascii=False) in instruction["content"]
    assert seen[0]["messages"][1] == {"role": "user", "content": "oi"}


def test_tool_calls_round_trip_with_ids_and_json_arguments() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return chat_response(
            {
                "content": None,
                "tool_calls": [
                    {"id": "call_a", "type": "function",
                     "function": {"name": "lookup_catalog",
                                  "arguments": '{"text": "barba", "sort": "price_asc"}'}},
                    {"id": "call_b", "type": "function",
                     "function": {"name": "request_human", "arguments": "not json"}},
                ],
            }
        )

    tools = [{"type": "function", "function": {"name": "lookup_catalog", "parameters": {}}}]
    history = [
        ChatMessage("user", "quanto custa?"),
        ChatMessage(
            "assistant",
            "",
            tool_calls=(
                ToolCall("lookup_catalog", {"text": "corte"}, id="call_prev"),
                ToolCall("search_knowledge", {"query": "horário"}),
            ),
        ),
        ChatMessage("tool", '{"items": []}', tool_name="lookup_catalog"),
        ChatMessage("tool", '{"sources": []}', tool_name="search_knowledge"),
    ]

    result = provider(handler).chat(history, tools=tools)

    sent = seen[0]
    assert sent["tools"] == tools
    assistant = sent["messages"][1]
    assert assistant["role"] == "assistant"
    assert assistant["tool_calls"][0] == {
        "id": "call_prev",
        "type": "function",
        "function": {"name": "lookup_catalog", "arguments": '{"text": "corte"}'},
    }
    synthesized = assistant["tool_calls"][1]["id"]
    assert synthesized
    assert sent["messages"][2] == {
        "role": "tool", "content": '{"items": []}', "tool_call_id": "call_prev"
    }
    assert sent["messages"][3] == {
        "role": "tool", "content": '{"sources": []}', "tool_call_id": synthesized
    }
    assert result.content == ""
    assert result.tool_calls == [
        ToolCall("lookup_catalog", {"text": "barba", "sort": "price_asc"}, id="call_a"),
        ToolCall("request_human", {"_raw": "not json"}, id="call_b"),
    ]


def test_tool_message_without_matching_call_is_rejected_before_sending() -> None:
    def handler(_: httpx.Request) -> httpx.Response:  # pragma: no cover - não chamado
        raise AssertionError("não deveria enviar")

    with pytest.raises(AIProviderError):
        provider(handler).chat(
            [ChatMessage("user", "x"), ChatMessage("tool", "{}", tool_name="lookup_catalog")]
        )


def test_tools_capability_disabled_raises_unsupported_without_request() -> None:
    def handler(_: httpx.Request) -> httpx.Response:  # pragma: no cover - não chamado
        raise AssertionError("não deveria enviar")

    with pytest.raises(AIProviderToolsUnsupportedError):
        provider(handler, supports_tools=False).chat(
            [ChatMessage("user", "x")], tools=[{"type": "function"}]
        )


def test_server_rejecting_tools_maps_to_unsupported_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": {"message": "This model does not support tools"}}
        )

    with pytest.raises(AIProviderToolsUnsupportedError):
        provider(handler).chat([ChatMessage("user", "x")], tools=[{"type": "function"}])


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(401, text=f"invalid key {KEY}"),
        httpx.Response(429, text="rate limited"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": None,
                                                           "refusal": "no"}}]}),
        httpx.Response(200, text="not json"),
        httpx.Response(307, headers={"Location": "https://evil.example/v1/chat/completions"}),
    ],
)
def test_errors_are_normalized_and_never_leak_the_key(response) -> None:
    with pytest.raises(AIProviderError) as caught:
        provider(lambda _r: response).chat([ChatMessage("user", "x")])
    assert not isinstance(caught.value, AIProviderToolsUnsupportedError)
    assert KEY not in str(caught.value)


def test_timeout_is_normalized() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("t", request=request)

    with pytest.raises(AIProviderError):
        provider(handler).embed("x")


def test_embeddings_batch_are_reordered_by_index_and_validated() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "object": "list",
                "model": "embed-model",
                "data": [
                    {"object": "embedding", "index": 1, "embedding": [0.3, 0.4]},
                    {"object": "embedding", "index": 0, "embedding": [0.1, 0.2]},
                ],
                "usage": {"prompt_tokens": 2, "total_tokens": 2},
            },
        )

    result = provider(handler).embed(["primeiro", "segundo"])

    assert str(seen[0].url) == f"{REMOTE}/embeddings"
    assert json.loads(seen[0].content) == {
        "model": "embed-model", "input": ["primeiro", "segundo"], "encoding_format": "float"
    }
    assert result == [[0.1, 0.2], [0.3, 0.4]]


@pytest.mark.parametrize(
    "data",
    [
        [{"index": 0, "embedding": [0.1, 0.2]}],
        [{"index": 0, "embedding": [0.1]}, {"index": 1, "embedding": [0.1, 0.2]}],
        [{"index": 0, "embedding": [0.1, 0.2]}, {"index": 0, "embedding": [0.1, 0.2]}],
        [{"index": 0, "embedding": [0.1, float("nan")]}, {"index": 1, "embedding": [1, 2]}],
        [{"index": 0, "embedding": "AAAA"}, {"index": 1, "embedding": [1, 2]}],
    ],
)
def test_invalid_embedding_payloads_raise(data) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        body = json.dumps({"data": data}, allow_nan=True)
        return httpx.Response(200, content=body, headers={"content-type": "application/json"})

    with pytest.raises(AIProviderError):
        provider(handler).embed(["a", "b"])


def test_endpoint_policy_applies_to_openai_compatible() -> None:
    with pytest.raises(ValueError, match="OPENAI_COMPATIBLE_API_KEY"):
        OpenAICompatibleProvider(
            api_key="", base_url="https://api.openai.com/v1", chat_model="m",
            embedding_model="e",
        )
    with pytest.raises(ValueError, match="local"):
        OpenAICompatibleProvider(api_key=KEY, base_url=LOCAL, chat_model="m", embedding_model="e")
    with pytest.raises(ValueError, match="offline"):
        OpenAICompatibleProvider(
            api_key=KEY, base_url=REMOTE, chat_model="m", embedding_model="e", offline=True
        )
    assert KEY not in repr(
        OpenAICompatibleProvider(api_key=KEY, base_url=REMOTE, chat_model="m", embedding_model="e")
    )


# --- Factories e configuração por função --------------------------------------------------

BASE = {
    "_env_file": None,
    "database_url": "postgresql+psycopg://guildbox@/guildbox?host=/tmp/pgsock",
    "redis_url": "redis://127.0.0.1:6379/0",
    "upstash_redis_url": "",
    "jwt_secret_key": "synthetic",
    "ai_provider": "ollama",
    "ollama_api_key": "",
    "ollama_base_url": "http://127.0.0.1:11434",
    "ollama_chat_model": "llama3.2:3b",
    "ollama_embedding_base_url": "http://127.0.0.1:11434",
    "ollama_embedding_api_key": "",
    "ollama_embedding_model": "embeddinggemma",
    "agent_router_base_url": "",
    "agent_router_api_key": "",
    "agent_router_model": "router-model",
    "scheduling_agent_v2_base_url": "",
    "scheduling_agent_v2_api_key": "",
    "scheduling_agent_v2_model": "sched-model",
    "openai_compatible_base_url": REMOTE,
    "openai_compatible_api_key": KEY,
    "openai_compatible_chat_model": "chat-model",
    "openai_compatible_embedding_base_url": "",
    "openai_compatible_embedding_api_key": "",
    "openai_compatible_embedding_model": "embed-model",
}


def make(**overrides) -> Settings:
    return Settings(**{**BASE, **overrides})


def test_each_function_can_select_openai_compatible_independently() -> None:
    settings = make(
        ai_provider="openai_compatible",
        agent_router_provider="ollama",
        scheduling_agent_v2_provider="openai_compatible",
        scheduling_agent_v2_base_url=LOCAL,
        embedding_provider="ollama",
    )

    chat = build_ai_provider(settings)
    router = build_router_provider(settings)
    scheduling = build_scheduling_agent_v2_provider(settings)
    embeddings = build_embedding_provider(settings)

    assert isinstance(chat, OpenAICompatibleProvider)
    assert (chat.base_url, chat.api_key, chat.chat_model) == (REMOTE, KEY, "chat-model")
    assert router.base_url == "http://127.0.0.1:11434" and router.api_key == ""
    assert isinstance(scheduling, OpenAICompatibleProvider)
    # URL própria diferente: nunca herda a chave remota.
    assert (scheduling.base_url, scheduling.api_key, scheduling.chat_model) == (
        LOCAL, "", "sched-model"
    )
    assert embeddings.embedding_model == "embeddinggemma"


def test_openai_compatible_embeddings_inherit_only_the_same_provider_endpoint() -> None:
    inherit = build_embedding_provider(make(embedding_provider="openai_compatible"))
    own = build_embedding_provider(
        make(
            embedding_provider="openai_compatible",
            openai_compatible_embedding_base_url=LOCAL,
        )
    )

    assert (inherit.embedding_base_url, inherit.embedding_api_key) == (REMOTE, KEY)
    assert (own.embedding_base_url, own.embedding_api_key) == (LOCAL, "")
    assert inherit.embedding_model == "embed-model"


def test_embedding_space_is_prefixed_for_openai_compatible() -> None:
    assert make(embedding_provider="openai_compatible").embedding_space == (
        "openai_compatible:embed-model"
    )
    assert make().embedding_space == "embeddinggemma"


def test_offline_profile_rejects_remote_openai_compatible_endpoints() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="OPENAI_COMPATIBLE_BASE_URL"):
        make(network_profile="offline")
    ok = make(
        network_profile="offline",
        openai_compatible_base_url=LOCAL,
        openai_compatible_api_key="",
        ai_provider="openai_compatible",
    )
    assert build_ai_provider(ok).offline is True
