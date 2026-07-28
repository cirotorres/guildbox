"""Respostas operacionais que dispensam chamada ao modelo."""

import unicodedata

from app.agents.models import Agent

GREETING_TERMS = (
    "oi",
    "oii",
    "oiii",
    "ola",
    "opa",
    "e ai",
    "eai",
    "iai",
    "eaew",
    "salve",
    "bom dia",
    "boa tarde",
    "boa noite",
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
    "como voce esta",
    "como vc esta",
)
GREETING_PREFIXES = (
    "oi",
    "oii",
    "oiii",
    "ola",
    "opa",
    "e ai",
    "eai",
    "iai",
    "salve",
    "bom dia",
    "boa tarde",
    "boa noite",
)
GREETING_SUFFIXES = (
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
)
THANKS_TERMS = (
    "obrigado",
    "obrigada",
    "obrigadao",
    "muito obrigado",
    "muito obrigada",
    "obg",
    "brigado",
    "brigada",
    "valeu",
    "vlw",
    "show obrigado",
    "show obrigada",
)
FAREWELL_TERMS = (
    "tchau",
    "xau",
    "ate logo",
    "ate mais",
    "ate depois",
    "falou",
    "flw",
    "vou nessa",
    "tenha um bom dia",
    "tenha uma boa tarde",
    "tenha uma boa noite",
)


def answer_if_instant(agent: Agent, message: str) -> str | None:
    normalized = _normalize(message)
    if _is_greeting(normalized):
        return (
            f"Olá! Tudo bem? Eu sou {agent.name}. "
            "Como posso te ajudar hoje?"
        )
    if _is_thanks(normalized):
        return "Eu que agradeço! Se precisar de mais alguma coisa, estou por aqui."
    if _is_farewell(normalized):
        return "Até mais! Quando precisar, é só me chamar por aqui."
    return None


def _is_greeting(normalized: str) -> bool:
    if normalized in GREETING_TERMS:
        return True
    remaining = f" {normalized} "
    for term in sorted(GREETING_TERMS, key=len, reverse=True):
        remaining = remaining.replace(f" {term} ", " ")
    if not remaining.strip():
        return True
    return any(
        normalized == f"{prefix} {suffix}"
        for prefix in GREETING_PREFIXES
        for suffix in GREETING_SUFFIXES
    )


def _is_thanks(normalized: str) -> bool:
    return normalized in THANKS_TERMS


def _is_farewell(normalized: str) -> bool:
    return normalized in FAREWELL_TERMS


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.strip().lower())
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = "".join(character if character.isalnum() else " " for character in value)
    return " ".join(value.split())
