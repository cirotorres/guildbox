"""Classificação semântica de intenção por exemplos vetoriais.

Esta camada é propositalmente pequena: ela não executa ações, não chama o LLM
de chat e não substitui validações determinísticas das capabilities. Ela apenas
compara a mensagem do cliente com exemplos versionados de intenção.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt

from app.agent_runtime.intents import AgentIntent
from app.ai.provider import AIProviderError, EmbeddingProvider, build_embedding_provider
from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class IntentEmbeddingMatch:
    intent: AgentIntent
    similarity: float
    margin: float


@dataclass(frozen=True)
class IntentExample:
    intent: AgentIntent
    text: str


@dataclass(frozen=True)
class _EmbeddedIntentExample:
    intent: AgentIntent
    text: str
    vector: list[float]


INTENT_EXAMPLES: tuple[IntentExample, ...] = (
    # Cumprimentos
    IntentExample(AgentIntent.GREETING, "oi tudo bem"),
    IntentExample(AgentIntent.GREETING, "olá bom dia"),
    IntentExample(AgentIntent.GREETING, "boa tarde como vai"),
    IntentExample(AgentIntent.GREETING, "boa noite"),
    # Agradecimentos
    IntentExample(AgentIntent.THANKS, "obrigado pela ajuda"),
    IntentExample(AgentIntent.THANKS, "valeu muito obrigado"),
    IntentExample(AgentIntent.THANKS, "show obrigado"),
    # Despedidas
    IntentExample(AgentIntent.FAREWELL, "tchau até mais"),
    IntentExample(AgentIntent.FAREWELL, "falou até depois"),
    IntentExample(AgentIntent.FAREWELL, "tenha uma boa noite"),
    # Confirmações curtas / fechamento sem ação
    IntentExample(AgentIntent.ACKNOWLEDGEMENT, "tá certo"),
    IntentExample(AgentIntent.ACKNOWLEDGEMENT, "beleza obrigado"),
    IntentExample(AgentIntent.ACKNOWLEDGEMENT, "ok combinado"),
    IntentExample(AgentIntent.ACKNOWLEDGEMENT, "entendi"),
    # Pedido de esclarecimento
    IntentExample(AgentIntent.CLARIFICATION_REQUEST, "não entendi"),
    IntentExample(AgentIntent.CLARIFICATION_REQUEST, "pode explicar melhor"),
    IntentExample(AgentIntent.CLARIFICATION_REQUEST, "como assim"),
    # Identidade do assistente
    IntentExample(AgentIntent.AGENT_IDENTITY_QUESTION, "você é uma agente virtual"),
    IntentExample(AgentIntent.AGENT_IDENTITY_QUESTION, "você é uma IA"),
    IntentExample(AgentIntent.AGENT_IDENTITY_QUESTION, "estou falando com uma pessoa"),
    IntentExample(AgentIntent.AGENT_IDENTITY_QUESTION, "você é robô ou humano"),
    # Pedido humano
    IntentExample(AgentIntent.HUMAN_REQUEST, "quero falar com um atendente"),
    IntentExample(AgentIntent.HUMAN_REQUEST, "pode chamar uma pessoa"),
    IntentExample(AgentIntent.HUMAN_REQUEST, "preciso de atendimento humano"),
    # Pergunta informativa sobre agenda
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "vocês trabalham com agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "é por ordem de chegada"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "precisa marcar horário antes"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "atendem com hora marcada"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "como funciona o agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "posso fazer agendamento com vocês"),
    IntentExample(AgentIntent.APPOINTMENT_INFO_QUESTION, "vocês fazem agendamento por aqui"),
    # Pedido operacional para criar agenda
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "quero marcar um horário"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "consegue agendar para mim"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "queria reservar amanhã"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "posso agendar um corte hoje"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "quero fazer um agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "queria fazer outro agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "posso fazer um agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "gostaria de realizar um agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "gostaria de fazer uma reserva"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "preciso marcar uma reunião"),
    IntentExample(AgentIntent.APPOINTMENT_CREATE_REQUEST, "gostaria de reservar um atendimento"),
    # Consulta de agendamento existente
    IntentExample(AgentIntent.APPOINTMENT_STATUS_QUESTION, "tudo certo com meu agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_STATUS_QUESTION, "meu horário está confirmado"),
    IntentExample(AgentIntent.APPOINTMENT_STATUS_QUESTION, "deu certo meu agendamento"),
    IntentExample(AgentIntent.APPOINTMENT_STATUS_QUESTION, "confirmou minha reserva"),
    # Agenda ambígua
    IntentExample(AgentIntent.APPOINTMENT_AMBIGUOUS, "tem horário"),
    IntentExample(AgentIntent.APPOINTMENT_AMBIGUOUS, "agenda"),
    IntentExample(AgentIntent.APPOINTMENT_AMBIGUOUS, "tem vaga amanhã"),
    IntentExample(AgentIntent.APPOINTMENT_AMBIGUOUS, "quais horários disponíveis"),
    # Perguntas gerais de negócio
    IntentExample(AgentIntent.BUSINESS_INFO_QUESTION, "qual o endereço da empresa"),
    IntentExample(AgentIntent.BUSINESS_INFO_QUESTION, "qual o horário de funcionamento"),
    IntentExample(AgentIntent.BUSINESS_INFO_QUESTION, "vocês ficam abertos até que horas"),
    IntentExample(AgentIntent.BUSINESS_INFO_QUESTION, "quais formas de pagamento aceitam"),
    IntentExample(AgentIntent.BUSINESS_INFO_QUESTION, "vocês aceitam pix"),
    # Geral
    IntentExample(AgentIntent.GENERAL, "quais serviços vocês oferecem"),
    IntentExample(AgentIntent.GENERAL, "qual o preço do corte"),
)

_CACHE_KEY: str | None = None
_EMBEDDED_EXAMPLES: list[_EmbeddedIntentExample] | None = None


def classify_intent_by_embedding(
    message: str,
    *,
    settings: Settings | None = None,
    provider: EmbeddingProvider | None = None,
) -> IntentEmbeddingMatch | None:
    """Retorna uma intenção somente quando a decisão vetorial for segura."""
    current_settings = settings or get_settings()
    if not current_settings.intent_embeddings_enabled:
        return None

    ranked = rank_intents_by_embedding(
        message,
        settings=current_settings,
        provider=provider,
    )
    if not ranked:
        return None

    best = ranked[0]
    if (
        best.similarity < current_settings.intent_embeddings_min_similarity
        or best.margin < current_settings.intent_embeddings_margin
    ):
        return None
    return best


def rank_intents_by_embedding(
    message: str,
    *,
    settings: Settings | None = None,
    provider: EmbeddingProvider | None = None,
    limit: int = 5,
) -> list[IntentEmbeddingMatch]:
    """Ranqueia intenções por similaridade sem aplicar corte de aceitação."""
    current_settings = settings or get_settings()
    if not current_settings.intent_embeddings_enabled:
        return []
    if not message.strip():
        return []

    selected_provider = provider or build_embedding_provider(current_settings)
    embedded_examples = _get_embedded_examples(current_settings, selected_provider)
    query_vector = selected_provider.embed(message[:1000])[0]
    best_by_intent: dict[AgentIntent, float] = {}
    for example in embedded_examples:
        similarity = _cosine_similarity(query_vector, example.vector)
        best_by_intent[example.intent] = max(
            similarity,
            best_by_intent.get(example.intent, -1.0),
        )
    ranked_scores = sorted(
        best_by_intent.items(),
        key=lambda item: item[1],
        reverse=True,
    )
    matches: list[IntentEmbeddingMatch] = []
    for intent, similarity in ranked_scores[:limit]:
        second_similarity = next(
            (score for candidate_intent, score in ranked_scores if candidate_intent != intent),
            -1.0,
        )
        matches.append(
            IntentEmbeddingMatch(
                intent=intent,
                similarity=similarity,
                margin=similarity - second_similarity,
            )
        )
    return matches


def clear_intent_embedding_cache() -> None:
    """Limpa cache em memória; usado por testes e útil para reloads futuros."""
    global _CACHE_KEY, _EMBEDDED_EXAMPLES
    _CACHE_KEY = None
    _EMBEDDED_EXAMPLES = None


def _get_embedded_examples(
    settings: Settings,
    provider: EmbeddingProvider,
) -> list[_EmbeddedIntentExample]:
    global _CACHE_KEY, _EMBEDDED_EXAMPLES
    cache_key = "|".join(
        (
            settings.ollama_embedding_base_url,
            settings.ollama_embedding_model,
            str(len(INTENT_EXAMPLES)),
        )
    )
    if _CACHE_KEY == cache_key and _EMBEDDED_EXAMPLES is not None:
        return _EMBEDDED_EXAMPLES

    vectors = provider.embed([example.text for example in INTENT_EXAMPLES])
    if len(vectors) != len(INTENT_EXAMPLES):
        raise AIProviderError("Quantidade inválida de embeddings de intenção")

    _EMBEDDED_EXAMPLES = [
        _EmbeddedIntentExample(
            intent=example.intent,
            text=example.text,
            vector=vector,
        )
        for example, vector in zip(INTENT_EXAMPLES, vectors, strict=True)
    ]
    _CACHE_KEY = cache_key
    return _EMBEDDED_EXAMPLES


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        return -1.0
    left_norm = sqrt(sum(value * value for value in left))
    right_norm = sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return -1.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


def _best_different_intent_similarity(
    ranked: list[IntentEmbeddingMatch],
    selected_intent: AgentIntent,
) -> float:
    for match in ranked:
        if match.intent != selected_intent:
            return match.similarity
    return -1.0
