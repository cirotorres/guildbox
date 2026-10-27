"""Fronteira única com os provedores de modelos de IA.

Regra crítica (doc 02 e doc 03): NENHUM outro módulo fala com OpenAI ou
qualquer provedor. Toda chamada passa por aqui. Isso permite trocar de
modelo/provedor sem impacto no restante do sistema (BR-038/039).
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings, get_settings


class AIProviderError(RuntimeError):
    """Falha segura e normalizada na comunicação com um provedor de IA."""


class AIProviderToolsUnsupportedError(AIProviderError):
    """O modelo configurado recusou `tools` (HTTP 400 "does not support tools")."""


@dataclass(frozen=True)
class ToolCall:
    """Chamada de ferramenta pedida pelo modelo (spec 0009)."""

    name: str
    arguments: dict[str, Any]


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

    def complete(self, context: str) -> AICompletion:
        """Recebe o contexto já construído e retorna a resposta do modelo."""
        ...


class EmbeddingProvider(Protocol):
    """Contrato mínimo para vetorização de um ou vários textos."""

    def embed(self, inputs: str | Sequence[str]) -> list[list[float]]:
        """Retorna um vetor para cada texto, preservando a ordem recebida."""
        ...


class OllamaProvider:
    """Cliente pequeno para chat e embeddings pela API nativa do Ollama."""

    _CHAT_SYSTEM_MESSAGE = (
        "Você é o modelo de resposta do GuildBox. Siga estritamente as regras "
        "do contexto enviado pelo usuário, use apenas os fatos fornecidos ali "
        "e devolva somente a resposta final ao cliente."
    )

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
    ) -> None:
        if not api_key.strip():
            raise ValueError("OLLAMA_API_KEY não configurada")
        if not base_url.strip():
            raise ValueError("OLLAMA_BASE_URL não configurada")

        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.chat_model = chat_model
        self.embedding_base_url = (embedding_base_url or base_url).rstrip("/")
        self.embedding_api_key = api_key if embedding_api_key is None else embedding_api_key
        self.embedding_model = embedding_model
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        # Esforço de raciocínio do Ollama (`think`), ex.: "low" nos modelos gpt-oss.
        self.think = think or None

    def complete(self, context: str) -> AICompletion:
        """Compatibilidade dos chamadores antigos; será removido na 0009."""
        # Alguns modelos do Ollama Cloud retornam conteúdo vazio quando recebem
        # somente uma mensagem system; por isso o contexto vai como user.
        return self.chat(
            [
                ChatMessage("system", self._CHAT_SYSTEM_MESSAGE),
                ChatMessage("user", context),
            ]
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
            if not isinstance(embedding, list) or not embedding:
                raise AIProviderError("Ollama retornou um embedding vazio ou inválido")
            if any(not isinstance(value, int | float) for value in embedding):
                raise AIProviderError("Ollama retornou um embedding não numérico")
            vector = [float(value) for value in embedding]
            dimensions.add(len(vector))
            validated.append(vector)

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


def build_ai_provider(settings: Settings | None = None) -> AIProvider:
    """Seleciona o provedor server-side sem permitir escolha pelo cliente."""
    current_settings = settings or get_settings()
    if current_settings.ai_provider.lower() != "ollama":
        raise ValueError(f"Provedor ainda não implementado: {current_settings.ai_provider}")

    return OllamaProvider(
        api_key=current_settings.ollama_api_key,
        base_url=current_settings.ollama_base_url,
        chat_model=current_settings.ollama_chat_model,
        embedding_base_url=current_settings.ollama_embedding_base_url,
        embedding_api_key=current_settings.ollama_embedding_api_key,
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.ollama_timeout_seconds,
    )


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Retorna somente o contrato necessário para indexação e retrieval."""
    provider = build_ai_provider(settings)
    if not isinstance(provider, OllamaProvider):
        raise ValueError("O provedor configurado não oferece embeddings.")
    return provider


def build_intent_provider(settings: Settings | None = None) -> AIProvider:
    """Retorna um provedor dedicado ao classificador de intenção."""
    current_settings = settings or get_settings()
    if current_settings.intent_classifier_provider.lower() != "ollama":
        raise ValueError(
            "Provedor de intenção ainda não implementado: "
            f"{current_settings.intent_classifier_provider}"
        )

    return OllamaProvider(
        api_key=current_settings.intent_classifier_api_key
        or current_settings.ollama_api_key,
        base_url=current_settings.intent_classifier_base_url
        or current_settings.ollama_base_url,
        chat_model=current_settings.intent_classifier_model,
        embedding_base_url=current_settings.ollama_embedding_base_url,
        embedding_api_key=current_settings.ollama_embedding_api_key,
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.intent_classifier_timeout_seconds,
    )


def build_router_provider(settings: Settings | None = None) -> AIProvider:
    """Provedor do planner do roteador (spec 0008); vazio reutiliza o Ollama padrão."""
    current_settings = settings or get_settings()
    if current_settings.agent_router_provider.lower() != "ollama":
        raise ValueError(
            "Provedor do roteador ainda não implementado: "
            f"{current_settings.agent_router_provider}"
        )

    return OllamaProvider(
        api_key=current_settings.agent_router_api_key or current_settings.ollama_api_key,
        base_url=current_settings.agent_router_base_url or current_settings.ollama_base_url,
        chat_model=current_settings.agent_router_model,
        embedding_base_url=current_settings.ollama_embedding_base_url,
        embedding_api_key=current_settings.ollama_embedding_api_key,
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.agent_router_timeout_seconds,
        think=current_settings.agent_router_think or None,
    )


def build_appointment_extractor_provider(settings: Settings | None = None) -> AIProvider:
    """Retorna um provedor dedicado ao extractor de agenda."""
    current_settings = settings or get_settings()
    if current_settings.appointment_extractor_provider.lower() != "ollama":
        raise ValueError(
            "Provedor de extractor de agenda ainda não implementado: "
            f"{current_settings.appointment_extractor_provider}"
        )

    return OllamaProvider(
        api_key=current_settings.appointment_extractor_api_key
        or current_settings.ollama_api_key,
        base_url=current_settings.appointment_extractor_base_url
        or current_settings.ollama_base_url,
        chat_model=current_settings.appointment_extractor_model,
        embedding_base_url=current_settings.ollama_embedding_base_url,
        embedding_api_key=current_settings.ollama_embedding_api_key,
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.appointment_extractor_timeout_seconds,
    )


def build_scheduling_agent_v2_provider(settings: Settings | None = None) -> AIProvider:
    """Retorna um provedor dedicado ao Scheduling Agent V2."""
    current_settings = settings or get_settings()
    if current_settings.scheduling_agent_v2_provider.lower() != "ollama":
        raise ValueError(
            "Provedor do Scheduling Agent V2 ainda não implementado: "
            f"{current_settings.scheduling_agent_v2_provider}"
        )

    return OllamaProvider(
        api_key=current_settings.scheduling_agent_v2_api_key
        or current_settings.ollama_api_key,
        base_url=current_settings.scheduling_agent_v2_base_url
        or current_settings.ollama_base_url,
        chat_model=current_settings.scheduling_agent_v2_model,
        embedding_base_url=current_settings.ollama_embedding_base_url,
        embedding_api_key=current_settings.ollama_embedding_api_key,
        embedding_model=current_settings.ollama_embedding_model,
        timeout_seconds=current_settings.scheduling_agent_v2_timeout_seconds,
    )


# Outros provedores podem implementar os mesmos contratos sem alterar o engine.


def _optional_non_negative_int(
    data: dict[str, object], field: str
) -> int | None:
    value = data.get(field)
    # bool herda de int em Python, mas não é uma métrica válida.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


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
