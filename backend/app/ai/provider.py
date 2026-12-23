"""Fronteira única com os provedores de modelos de IA.

Regra crítica (doc 02 e doc 03): NENHUM outro módulo fala com OpenAI ou
qualquer provedor. Toda chamada passa por aqui. Isso permite trocar de
modelo/provedor sem impacto no restante do sistema (BR-038/039).
"""

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.network_policy import resolve_endpoint, same_endpoint


class AIProviderError(RuntimeError):
    """Falha segura e normalizada na comunicação com um provedor de IA."""


class AIProviderToolsUnsupportedError(AIProviderError):
    """O modelo configurado recusou `tools` (HTTP 400 "does not support tools")."""


@dataclass(frozen=True)
class ToolCall:
    """Chamada de ferramenta pedida pelo modelo (spec 0009)."""

    name: str
    arguments: dict[str, Any]
    # Identificador do provedor (OpenAI-compatible); o Ollama não usa.
    id: str | None = None


@dataclass(frozen=True)
class AICompletionUsage:
    """Métricas técnicas informadas pelo provedor, nunca estimadas pelo texto."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    total_duration_ns: int | None = None
    load_duration_ns: int | None = None
    prompt_duration_ns: int | None = None
    generation_duration_ns: int | None = None


@dataclass(frozen=True)
class AICompletion:
    """Resposta interna do provedor; métricas não fazem parte da API pública."""

    content: str
    provider: str
    model: str
    usage: AICompletionUsage
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass(frozen=True)
class ChatMessage:
    """Uma mensagem real do chat; a ordem da lista é a ordem enviada ao modelo.

    `tool_calls` acompanha a mensagem `assistant` que pediu ferramentas e
    `tool_name` a mensagem `tool` com o resultado (spec 0009).
    """

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_name: str | None = None

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.tool_calls:
            payload["tool_calls"] = [
                {"function": {"name": call.name, "arguments": call.arguments}}
                for call in self.tool_calls
            ]
        if self.tool_name is not None:
            payload["tool_name"] = self.tool_name
        return payload


def default_transport() -> httpx.BaseTransport | None:
    """Transporte usado quando nenhum é injetado; os testes o trocam por um que falha."""
    return None


class AIProvider(Protocol):
    """Contrato mínimo de um provedor de IA."""

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        response_format: dict | None = None,
        tools: list[dict] | None = None,
    ) -> AICompletion:
        """Envia as mensagens na ordem recebida; `response_format` vira JSON schema."""
        ...



class EmbeddingProvider(Protocol):
    """Contrato mínimo para vetorização de um ou vários textos."""

    def embed(self, inputs: str | Sequence[str]) -> list[list[float]]:
        """Retorna um vetor para cada texto, preservando a ordem recebida."""
        ...


class OllamaProvider:
    """Cliente pequeno para chat e embeddings pela API nativa do Ollama.

    Local ou remoto é decidido pela política de `app.core.network_policy`:
    loopback nunca recebe chave, host Cloud exige chave, sem chave não há
    header Authorization e cada chave só acompanha o endpoint dela.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        chat_model: str,
        embedding_model: str,
        embedding_base_url: str | None = None,
        embedding_api_key: str | None = None,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        think: str | None = None,
        offline: bool = False,
        setting_name: str = "OLLAMA_BASE_URL",
        key_setting_name: str = "OLLAMA_API_KEY",
        embedding_setting_name: str = "OLLAMA_EMBEDDING_BASE_URL",
        embedding_key_setting_name: str = "OLLAMA_EMBEDDING_API_KEY",
    ) -> None:
        endpoint = resolve_endpoint(
            base_url,
            api_key,
            setting_name=setting_name,
            key_setting_name=key_setting_name,
            offline=offline,
        )
        if embedding_base_url is None or same_endpoint(embedding_base_url, endpoint.base_url):
            # Mesmo endpoint: a chave pode ser reaproveitada sem vazar.
            embedding_endpoint = resolve_endpoint(
                endpoint.base_url,
                endpoint.api_key if embedding_api_key is None else embedding_api_key,
                setting_name=embedding_setting_name if embedding_base_url else setting_name,
                key_setting_name=embedding_key_setting_name,
                offline=offline,
            )
        else:
            # Outro host nunca herda a chave do chat.
            embedding_endpoint = resolve_endpoint(
                embedding_base_url,
                embedding_api_key,
                setting_name=embedding_setting_name,
                key_setting_name=embedding_key_setting_name,
                offline=offline,
            )

        self.offline = offline
        self.base_url = endpoint.base_url
        self.api_key = endpoint.api_key or ""
        self.chat_model = chat_model
        self.embedding_base_url = embedding_endpoint.base_url
        self.embedding_api_key = embedding_endpoint.api_key or ""
        self.embedding_model = embedding_model
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        # Esforço de raciocínio do Ollama (`think`), ex.: "low" nos modelos gpt-oss.
        self.think = think or None

    def __repr__(self) -> str:  # nunca expõe credenciais
        return (
            f"OllamaProvider(base_url={self.base_url!r}, chat_model={self.chat_model!r}, "
            f"embedding_base_url={self.embedding_base_url!r}, offline={self.offline})"
        )

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        response_format: dict | None = None,
        tools: list[dict] | None = None,
    ) -> AICompletion:
        """Executa uma resposta sem streaming com as mensagens como estão.

        Com `tools`, o modelo pode devolver `tool_calls` em vez de texto.
        """
        if not self.chat_model.strip():
            raise ValueError("OLLAMA_CHAT_MODEL não configurado")

        payload: dict[str, object] = {
            "model": self.chat_model,
            "messages": [message.to_payload() for message in messages],
            "stream": False,
        }
        if response_format is not None:
            payload["format"] = response_format
        if tools:
            payload["tools"] = tools
        if self.think is not None:
            payload["think"] = self.think
        data = self._post("/api/chat", payload)
        message = data.get("message")
        if not isinstance(message, dict):
            raise AIProviderError("Ollama retornou uma resposta de chat inválida")
        tool_calls = _parse_tool_calls(message.get("tool_calls"))
        content = message.get("content")
        if content is None and tool_calls:
            content = ""
        if not isinstance(content, str) or (not content.strip() and not tool_calls):
            raise AIProviderError("Ollama retornou uma resposta de chat inválida")
        input_tokens = _optional_non_negative_int(data, "prompt_eval_count")
        output_tokens = _optional_non_negative_int(data, "eval_count")
        reported_model = data.get("model")
        return AICompletion(
            content=content,
            provider="ollama",
            model=(
                reported_model
                if isinstance(reported_model, str) and reported_model.strip()
                else self.chat_model
            ),
            usage=AICompletionUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=(
                    input_tokens + output_tokens
                    if input_tokens is not None and output_tokens is not None
                    else None
                ),
                total_duration_ns=_optional_non_negative_int(data, "total_duration"),
                load_duration_ns=_optional_non_negative_int(data, "load_duration"),
                prompt_duration_ns=_optional_non_negative_int(
                    data, "prompt_eval_duration"
                ),
                generation_duration_ns=_optional_non_negative_int(
                    data, "eval_duration"
                ),
            ),
            tool_calls=tool_calls,
        )

    def embed(self, inputs: str | Sequence[str]) -> list[list[float]]:
        """Gera embeddings normalizados pelo endpoint nativo `/api/embed`."""
        if not self.embedding_model.strip():
            raise ValueError("OLLAMA_EMBEDDING_MODEL não configurado")

        normalized_inputs = [inputs] if isinstance(inputs, str) else list(inputs)
        if not normalized_inputs or any(not item.strip() for item in normalized_inputs):
            raise ValueError("inputs de embedding não podem estar vazios")

        data = self._post(
            "/api/embed",
            {"model": self.embedding_model, "input": normalized_inputs},
            base_url=self.embedding_base_url,
            api_key=self.embedding_api_key,
        )
        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(normalized_inputs):
            raise AIProviderError("Ollama retornou uma quantidade inválida de embeddings")

        dimensions: set[int] = set()
        validated: list[list[float]] = []
        for embedding in embeddings:
            validated.append(_finite_vector(embedding, "Ollama"))
            dimensions.add(len(validated[-1]))

        if len(dimensions) != 1:
            raise AIProviderError("Ollama retornou embeddings com dimensões diferentes")
        return validated

    def _post(
        self,
        path: str,
        payload: dict[str, object],
        *,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> dict[str, object]:
        selected_key = self.api_key if api_key is None else api_key
        headers = {"Authorization": f"Bearer {selected_key}"} if selected_key else {}
        try:
            with httpx.Client(
                base_url=base_url or self.base_url,
                headers=headers,
                timeout=self.timeout_seconds,
                transport=self.transport or default_transport(),
                # Proxies do ambiente e redirects nunca desviam o destino configurado.
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = client.post(path, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 400 and "does not support tools" in exc.response.text:
                raise AIProviderToolsUnsupportedError(
                    f"Ollama recusou {path}: o modelo não aceita tools"
                ) from exc
            raise AIProviderError(f"Ollama recusou {path} com HTTP {status}") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise AIProviderError("Falha ao consultar o Ollama") from exc

        if not isinstance(data, dict):
            raise AIProviderError("Ollama retornou um payload inválido")
        return data


class OpenAICompatibleProvider:
    """Chat e embeddings pelo protocolo OpenAI-compatible (`/chat/completions`, `/embeddings`).

    Spec 0010 (P1). Só o protocolo é suportado; capacidades (tools, saída
    estruturada) são declaradas pelo operador, pois variam entre servidores.
    Mesma política de endpoint/credencial do Ollama.
    """

    provider_name = "openai_compatible"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        chat_model: str,
        embedding_model: str,
        embedding_base_url: str | None = None,
        embedding_api_key: str | None = None,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        offline: bool = False,
        supports_tools: bool = True,
        structured_output: Literal["json_schema", "json_object"] = "json_schema",
        setting_name: str = "OPENAI_COMPATIBLE_BASE_URL",
        key_setting_name: str = "OPENAI_COMPATIBLE_API_KEY",
        embedding_setting_name: str = "OPENAI_COMPATIBLE_EMBEDDING_BASE_URL",
        embedding_key_setting_name: str = "OPENAI_COMPATIBLE_EMBEDDING_API_KEY",
    ) -> None:
        endpoint = resolve_endpoint(
            base_url, api_key, setting_name=setting_name,
            key_setting_name=key_setting_name, offline=offline,
        )
        if embedding_base_url is None or same_endpoint(embedding_base_url, endpoint.base_url):
            embedding_endpoint = resolve_endpoint(
                endpoint.base_url,
                endpoint.api_key if embedding_api_key is None else embedding_api_key,
                setting_name=embedding_setting_name if embedding_base_url else setting_name,
                key_setting_name=embedding_key_setting_name,
                offline=offline,
            )
        else:
            embedding_endpoint = resolve_endpoint(
                embedding_base_url, embedding_api_key, setting_name=embedding_setting_name,
                key_setting_name=embedding_key_setting_name, offline=offline,
            )
        if structured_output not in ("json_schema", "json_object"):
            raise ValueError("OPENAI_COMPATIBLE_STRUCTURED_OUTPUT inválido")
        self.offline = offline
        self.base_url = endpoint.base_url
        self.api_key = endpoint.api_key or ""
        self.chat_model = chat_model
        self.embedding_base_url = embedding_endpoint.base_url
        self.embedding_api_key = embedding_endpoint.api_key or ""
        self.embedding_model = embedding_model
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        self.supports_tools = supports_tools
        self.structured_output = structured_output

    def __repr__(self) -> str:  # nunca expõe credenciais
        return (
            f"OpenAICompatibleProvider(base_url={self.base_url!r}, "
            f"chat_model={self.chat_model!r}, offline={self.offline})"
        )

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        response_format: dict | None = None,
        tools: list[dict] | None = None,
    ) -> AICompletion:
        if not self.chat_model.strip():
            raise ValueError("Modelo de chat OpenAI-compatible não configurado")
        if tools and not self.supports_tools:
            # Mesmo contrato do Ollama sem tools: o runtime cai no modo `llm`.
            raise AIProviderToolsUnsupportedError(
                "Provedor OpenAI-compatible configurado sem suporte a tools"
            )
        wire_messages = _openai_messages(messages)
        payload: dict[str, object] = {"model": self.chat_model, "stream": False}
        if response_format is not None:
            if self.structured_output == "json_schema":
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "guildbox_response",
                        "schema": response_format,
                        "strict": False,
                    },
                }
            else:
                payload["response_format"] = {"type": "json_object"}
                schema_text = json.dumps(response_format, ensure_ascii=False)
                wire_messages.insert(0, {
                    "role": "system",
                    "content": (
                        "Responda somente com um objeto JSON válido que siga este JSON "
                        f"Schema: {schema_text}"
                    ),
                })
        payload["messages"] = wire_messages
        if tools:
            payload["tools"] = tools
        data = self._post("/chat/completions", payload, base_url=self.base_url,
                          api_key=self.api_key)
        choices = data.get("choices")
        first = choices[0] if isinstance(choices, list) and choices else None
        message = first.get("message") if isinstance(first, dict) else None
        if not isinstance(message, dict):
            raise AIProviderError("Provedor OpenAI-compatible retornou um chat inválido")
        tool_calls = _parse_openai_tool_calls(message.get("tool_calls"))
        content = message.get("content")
        if content is None and tool_calls:
            content = ""
        if not isinstance(content, str) or (not content.strip() and not tool_calls):
            raise AIProviderError("Provedor OpenAI-compatible retornou um chat vazio ou recusado")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        reported_model = data.get("model")
        return AICompletion(
            content=content,
            provider=self.provider_name,
            model=(
                reported_model
                if isinstance(reported_model, str) and reported_model.strip()
                else self.chat_model
            ),
            usage=AICompletionUsage(
                input_tokens=_optional_non_negative_int(usage, "prompt_tokens"),
                output_tokens=_optional_non_negative_int(usage, "completion_tokens"),
                total_tokens=_optional_non_negative_int(usage, "total_tokens"),
            ),
            tool_calls=tool_calls,
        )

    def embed(self, inputs: str | Sequence[str]) -> list[list[float]]:
        if not self.embedding_model.strip():
            raise ValueError("Modelo de embeddings OpenAI-compatible não configurado")
        normalized_inputs = [inputs] if isinstance(inputs, str) else list(inputs)
        if not normalized_inputs or any(not item.strip() for item in normalized_inputs):
            raise ValueError("inputs de embedding não podem estar vazios")
        data = self._post(
            "/embeddings",
            {"model": self.embedding_model, "input": normalized_inputs,
             "encoding_format": "float"},
            base_url=self.embedding_base_url,
            api_key=self.embedding_api_key,
        )
        items = data.get("data")
        label = "Provedor OpenAI-compatible"
        if not isinstance(items, list) or len(items) != len(normalized_inputs):
            raise AIProviderError(f"{label} retornou uma quantidade inválida de embeddings")
        by_index: dict[int, list[float]] = {}
        for item in items:
            index = item.get("index") if isinstance(item, dict) else None
            if isinstance(index, bool) or not isinstance(index, int) or index in by_index:
                raise AIProviderError(f"{label} retornou índices de embedding inválidos")
            by_index[index] = _finite_vector(item.get("embedding"), label)
        if sorted(by_index) != list(range(len(normalized_inputs))):
            raise AIProviderError(f"{label} retornou índices de embedding inválidos")
        vectors = [by_index[index] for index in range(len(normalized_inputs))]
        if len({len(vector) for vector in vectors}) != 1:
            raise AIProviderError(f"{label} retornou embeddings com dimensões diferentes")
        return vectors

    def _post(
        self, path: str, payload: dict[str, object], *, base_url: str, api_key: str
    ) -> dict[str, object]:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        try:
            with httpx.Client(
                base_url=base_url,
                headers=headers,
                timeout=self.timeout_seconds,
                transport=self.transport or default_transport(),
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = client.post(path, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            body = exc.response.text.lower()
            if status == 400 and "tool" in body and "support" in body:
                raise AIProviderToolsUnsupportedError(
                    f"Provedor OpenAI-compatible recusou {path}: o modelo não aceita tools"
                ) from exc
            raise AIProviderError(
                f"Provedor OpenAI-compatible recusou {path} com HTTP {status}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise AIProviderError("Falha ao consultar o provedor OpenAI-compatible") from exc
        if not isinstance(data, dict):
            raise AIProviderError("Provedor OpenAI-compatible retornou um payload inválido")
        return data


def _openai_messages(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Converte o histórico interno; `tool` é ligada à chamada pendente (ID real ou sintético)."""
    wire: list[dict[str, Any]] = []
    pending: list[tuple[str, str]] = []
    for position, message in enumerate(messages):
        if message.role == "tool":
            match = next(
                (item for item in pending if item[1] == message.tool_name),
                pending[0] if pending else None,
            )
            if match is None:
                raise AIProviderError("Mensagem de ferramenta sem chamada correspondente")
            pending.remove(match)
            wire.append({"role": "tool", "content": message.content, "tool_call_id": match[0]})
            continue
        item: dict[str, Any] = {"role": message.role, "content": message.content}
        if message.tool_calls:
            pending = []
            calls = []
            for index, call in enumerate(message.tool_calls):
                call_id = call.id or f"call_{position}_{index}"
                pending.append((call_id, call.name))
                calls.append({
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments, ensure_ascii=False),
                    },
                })
            item["tool_calls"] = calls
        wire.append(item)
    return wire


def _parse_openai_tool_calls(raw: object) -> list[ToolCall]:
    if not isinstance(raw, list):
        return []
    calls: list[ToolCall] = []
    for item in raw:
        function = item.get("function") if isinstance(item, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            continue
        arguments: object = function.get("arguments") or {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                arguments = {"_raw": arguments}
        if not isinstance(arguments, dict):
            arguments = {"_raw": arguments}
        call_id = item.get("id") if isinstance(item.get("id"), str) else None
        calls.append(ToolCall(function["name"], arguments, id=call_id))
    return calls


def _is_offline(settings: Settings) -> bool:
    return settings.network_profile == "offline"


_PROVIDERS = ("ollama", "openai_compatible")


def _provider_defaults(settings: Settings, provider: str) -> tuple[str, str, str, str]:
    """URL, chave e nomes das variáveis do endpoint padrão de um provedor."""
    if provider == "openai_compatible":
        return (
            settings.openai_compatible_base_url,
            settings.openai_compatible_api_key,
            "OPENAI_COMPATIBLE_BASE_URL",
            "OPENAI_COMPATIBLE_API_KEY",
        )
    return settings.ollama_base_url, settings.ollama_api_key, "OLLAMA_BASE_URL", "OLLAMA_API_KEY"


def _function_endpoint(
    own_url: str, own_key: str, settings: Settings, prefix: str, provider: str = "ollama"
) -> tuple[str, str, str, str]:
    """URL/chave de uma função (router, agenda) e nomes das variáveis usadas.

    Precedência: URL própria vazia herda URL e, sem chave própria, a chave padrão do provedor
    escolhido; URL própria igual à padrão herda a chave se a própria estiver
    vazia; URL própria diferente usa somente a chave própria (vazia = sem
    Authorization). Nunca herda credencial de outro provedor ou host.
    """
    default_url, default_key, url_name, key_name = _provider_defaults(settings, provider)
    if not own_url.strip():
        return (
            default_url, own_key or default_key, url_name,
            f"{prefix}_API_KEY" if own_key.strip() else key_name,
        )
    if same_endpoint(own_url, default_url) and not own_key.strip():
        return own_url, default_key, f"{prefix}_BASE_URL", key_name
    return own_url, own_key, f"{prefix}_BASE_URL", f"{prefix}_API_KEY"


def _openai_compatible(settings: Settings, **values: Any) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        offline=_is_offline(settings),
        supports_tools=settings.openai_compatible_supports_tools,
        structured_output=settings.openai_compatible_structured_output,
        **values,
    )


def _provider_for_function(
    settings: Settings,
    *,
    provider: str,
    own_url: str,
    own_key: str,
    prefix: str,
    chat_model: str,
    timeout_seconds: float,
    think: str | None = None,
) -> AIProvider:
    url, key, url_name, key_name = _function_endpoint(own_url, own_key, settings, prefix, provider)
    if provider == "openai_compatible":
        return _openai_compatible(
            settings,
            api_key=key,
            base_url=url,
            chat_model=chat_model,
            embedding_model="",
            timeout_seconds=timeout_seconds,
            setting_name=url_name,
            key_setting_name=key_name,
        )
    return OllamaProvider(
        api_key=key,
        base_url=url,
        chat_model=chat_model,
        # Mesmo endpoint do chat: `embed` não é usado por estas funções.
        embedding_model=settings.ollama_embedding_model,
        timeout_seconds=timeout_seconds,
        think=think,
        offline=_is_offline(settings),
        setting_name=url_name,
        key_setting_name=key_name,
    )


def build_ai_provider(settings: Settings | None = None) -> AIProvider:
    """Seleciona o provedor do chat principal server-side, sem escolha pelo cliente."""
    current_settings = settings or get_settings()
    selected = current_settings.ai_provider.lower()
    if selected == "openai_compatible":
        return _openai_compatible(
            current_settings,
            api_key=current_settings.openai_compatible_api_key,
            base_url=current_settings.openai_compatible_base_url,
            chat_model=current_settings.openai_compatible_chat_model,
            embedding_model="",
            timeout_seconds=current_settings.openai_compatible_timeout_seconds,
        )
    if selected != "ollama":
        raise ValueError(f"Provedor ainda não implementado: {current_settings.ai_provider}")

    return OllamaProvider(
        api_key=current_settings.ollama_api_key,
        base_url=current_settings.ollama_base_url,
        chat_model=current_settings.ollama_chat_model,
        # Chat must not validate or depend on a separate embedding endpoint.
        # Embedding callers use build_embedding_provider exclusively.
        embedding_model="",
        timeout_seconds=current_settings.ollama_timeout_seconds,
        offline=_is_offline(current_settings),
    )


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Provedor de embeddings independente do chat (spec 0010)."""
    current_settings = settings or get_settings()
    selected = current_settings.embedding_provider.lower()
    if selected == "openai_compatible":
        own_url = current_settings.openai_compatible_embedding_base_url
        url, key, url_name, key_name = _function_endpoint(
            own_url,
            current_settings.openai_compatible_embedding_api_key,
            current_settings,
            "OPENAI_COMPATIBLE_EMBEDDING",
            "openai_compatible",
        )
        return _openai_compatible(
            current_settings,
            api_key=key,
            base_url=url,
            chat_model="",
            embedding_model=current_settings.openai_compatible_embedding_model,
            timeout_seconds=current_settings.openai_compatible_timeout_seconds,
            setting_name=url_name,
            key_setting_name=key_name,
        )
    if selected != "ollama":
        raise ValueError(
            f"Provedor de embeddings ainda não implementado: {current_settings.embedding_provider}"
        )
    return OllamaProvider(
        api_key=current_settings.ollama_embedding_api_key,
        base_url=current_settings.ollama_embedding_base_url,
        chat_model="",
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.ollama_timeout_seconds,
        offline=_is_offline(current_settings),
        setting_name="OLLAMA_EMBEDDING_BASE_URL",
        key_setting_name="OLLAMA_EMBEDDING_API_KEY",
    )


def build_router_provider(settings: Settings | None = None) -> AIProvider:
    """Provedor do planner do roteador (spec 0008); vazio reutiliza o endpoint padrão."""
    current_settings = settings or get_settings()
    selected = current_settings.agent_router_provider.lower()
    if selected not in _PROVIDERS:
        raise ValueError(
            "Provedor do roteador ainda não implementado: "
            f"{current_settings.agent_router_provider}"
        )
    return _provider_for_function(
        current_settings,
        provider=selected,
        own_url=current_settings.agent_router_base_url,
        own_key=current_settings.agent_router_api_key,
        prefix="AGENT_ROUTER",
        chat_model=current_settings.agent_router_model,
        timeout_seconds=current_settings.agent_router_timeout_seconds,
        think=current_settings.agent_router_think or None,
    )


def build_scheduling_agent_v2_provider(settings: Settings | None = None) -> AIProvider:
    """Retorna um provedor dedicado ao Scheduling Agent V2."""
    current_settings = settings or get_settings()
    selected = current_settings.scheduling_agent_v2_provider.lower()
    if selected not in _PROVIDERS:
        raise ValueError(
            "Provedor do Scheduling Agent V2 ainda não implementado: "
            f"{current_settings.scheduling_agent_v2_provider}"
        )
    return _provider_for_function(
        current_settings,
        provider=selected,
        own_url=current_settings.scheduling_agent_v2_base_url,
        own_key=current_settings.scheduling_agent_v2_api_key,
        prefix="SCHEDULING_AGENT_V2",
        chat_model=current_settings.scheduling_agent_v2_model,
        timeout_seconds=current_settings.scheduling_agent_v2_timeout_seconds,
    )


# Outros provedores podem implementar os mesmos contratos sem alterar o engine.


def _optional_non_negative_int(
    data: dict[str, Any], field: str
) -> int | None:
    value = data.get(field)
    # bool herda de int em Python, mas não é uma métrica válida.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _finite_vector(embedding: object, provider_label: str) -> list[float]:
    """Vetor não vazio só de números finitos (bool não conta como número)."""
    if not isinstance(embedding, list) or not embedding:
        raise AIProviderError(f"{provider_label} retornou um embedding vazio ou inválido")
    if any(isinstance(value, bool) or not isinstance(value, int | float) for value in embedding):
        raise AIProviderError(f"{provider_label} retornou um embedding não numérico")
    vector = [float(value) for value in embedding]
    if not all(math.isfinite(value) for value in vector):
        raise AIProviderError(f"{provider_label} retornou um embedding com valores não finitos")
    return vector


def _parse_tool_calls(raw: object) -> list[ToolCall]:
    """`message.tool_calls` do Ollama; argumentos em texto JSON também são aceitos."""
    if not isinstance(raw, list):
        return []
    calls: list[ToolCall] = []
    for item in raw:
        function = item.get("function") if isinstance(item, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            continue
        arguments = function.get("arguments") or {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                arguments = {"_raw": arguments}
        if not isinstance(arguments, dict):
            arguments = {"_raw": arguments}
        calls.append(ToolCall(function["name"], arguments))
    return calls
