"""Smoke test manual e seguro para o Ollama Cloud.

Não é executado pela aplicação nem pelos testes automatizados. Exibe somente a
resposta curta do chat e a dimensão do embedding, nunca a chave ou o vetor.
"""

from app.ai.provider import AIProviderError, ChatMessage, OllamaProvider
from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    provider = OllamaProvider(
        api_key=settings.ollama_api_key,
        base_url=settings.ollama_base_url,
        chat_model=settings.ollama_chat_model,
        embedding_base_url=settings.ollama_embedding_base_url,
        embedding_api_key=settings.ollama_embedding_api_key,
        embedding_model=settings.ollama_embedding_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )

    failures = 0
    try:
        vector = provider.embed("GuildBox atende pequenas empresas.")[0]
        print(f"Embedding Ollama recebido: {len(vector)} dimensões")
    except AIProviderError as exc:
        failures += 1
        print(f"Embedding Ollama falhou: {exc}")

    if settings.ollama_chat_model:
        try:
            answer = provider.chat(
                [ChatMessage("user", "Responda apenas: conexão Ollama funcionando")]
            )
            print(f"Chat Ollama: {answer.content.strip()}")
        except AIProviderError as exc:
            failures += 1
            print(f"Chat Ollama falhou: {exc}")
    else:
        print("Chat não testado: OLLAMA_CHAT_MODEL ainda não foi definido")

    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
