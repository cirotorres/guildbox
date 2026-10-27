"""Guardrails determinísticos que rodam antes do planner (specs 0008 e 0009)."""

import re
import unicodedata

# Pedido explícito de pessoa/atendente: o guardrail mais barato e de maior
# consequência, por isso continua por regex antes do planner.
HUMAN_PATTERNS = (
    r"\b(falar|conversar)\s+com\s+(um\s+|uma\s+)?(humano|atendente|pessoa|alguem)\b",
    r"\bchamar\s+(um\s+|uma\s+)?(humano|atendente|pessoa)\b",
    r"\bquero\s+(um\s+|uma\s+)?(humano|atendente|pessoa)\b",
    r"\batendimento\s+humano\b",
)


def normalize_message(value: str) -> str:
    """Minúsculas, sem acento e sem pontuação, com espaços simples."""
    value = unicodedata.normalize("NFKD", value.strip().lower())
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = "".join(character if character.isalnum() else " " for character in value)
    return " ".join(value.split())


def is_explicit_human_request(message: str) -> bool:
    """Pedido explícito de pessoa/atendente: handoff sem chamar o planner."""
    normalized = normalize_message(message)
    return any(re.search(pattern, normalized) for pattern in HUMAN_PATTERNS)
