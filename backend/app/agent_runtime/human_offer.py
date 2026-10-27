"""Leitura determinística da resposta a uma oferta de humano.

Usada pelo pipeline no modo `deterministic` e pelo fallback do roteador `llm`
(para a resposta ser a mesma nos dois modos). Sai na 0009, substituída por
`human_offer_reply` do planner.
"""

from unicodedata import normalize

_CONFIRMATIONS = {
    "sim",
    "pode",
    "pode sim",
    "por favor",
    "chame",
    "chama",
    "chamar",
    "pode chamar",
    "pode chamar sim",
    "quero",
    "quero sim",
    "quero atendimento humano",
    "quero falar com atendente",
}
_DECLINES = {
    "nao",
    "nao precisa",
    "nao precisa nao",
    "nao quero",
    "nao chame",
    "nao chamar",
    "sem necessidade",
    "deixa",
    "deixa pra la",
    "obrigado nao",
    "obrigada nao",
}


def confirms_human_offer(message: str) -> bool:
    return clean_short_reply(message) in _CONFIRMATIONS


def declines_human_offer(message: str) -> bool:
    return clean_short_reply(message) in _DECLINES


def clean_short_reply(message: str) -> str:
    folded = normalize("NFKD", message.casefold()).encode("ascii", "ignore").decode()
    return " ".join(
        "".join(character if character.isalnum() else " " for character in folded).split()
    )
