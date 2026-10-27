"""Validação determinística mínima antes de devolver uma resposta do Playground."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unicodedata import normalize

SAFE_FALLBACK = (
    "Não encontrei informação segura nas bases. Vou chamar atendimento humano "
    "para ajudar."
)
HUMAN_OFFER_FALLBACK = (
    "Não encontrei essa informação com segurança nas minhas bases. "
    "Quer que eu chame um atendente humano para te ajudar com isso?"
)
HANDOFF_MARKER = "[NEEDS_HUMAN]"
HUMAN_OFFER_WARNING = "human_offer_pending"
INSTRUCTION_LEAK_WARNING = "instruction_leak"
# Itens curtos ("brinde", "política") aparecem em respostas legítimas.
_LEAK_MIN_CHARACTERS = 12
_INSUFFICIENT_INFORMATION_SIGNALS = (
    "nao encontrei informacao",
    "nao encontrei uma informacao",
    "nao tenho informacao suficiente",
    "nao tenho uma informacao segura",
    "nao tenho essa informacao",
    "nao possuo informacao suficiente",
    "nao possuo essa informacao",
)


@dataclass(frozen=True)
class ValidatedAnswer:
    answer: str
    needs_human: bool
    warning: str | None = None


def validate_answer(
    answer: str,
    *,
    has_evidence: bool,
    max_characters: int,
    agent: Any | None = None,
) -> ValidatedAnswer:
    """Falha de forma conservadora quando não há evidência ou saída válida."""
    if not has_evidence:
        return ValidatedAnswer(HUMAN_OFFER_FALLBACK, False, HUMAN_OFFER_WARNING)

    cleaned = answer.strip()
    if not cleaned or len(cleaned) > max_characters:
        return ValidatedAnswer(SAFE_FALLBACK, True, "answer_rejected")
    marked_for_handoff = cleaned.startswith(HANDOFF_MARKER)
    if marked_for_handoff:
        cleaned = cleaned.removeprefix(HANDOFF_MARKER).strip()
    if marked_for_handoff or _admits_insufficient_information(cleaned):
        return ValidatedAnswer(HUMAN_OFFER_FALLBACK, False, HUMAN_OFFER_WARNING)
    if agent is not None and leak_check(cleaned, agent):
        return ValidatedAnswer(HUMAN_OFFER_FALLBACK, False, INSTRUCTION_LEAK_WARNING)
    return ValidatedAnswer(cleaned, False)


def leak_check(answer: str, agent: Any) -> bool:
    """A resposta repete literalmente um "nunca prometa" ou assunto proibido?"""
    folded_answer = _collapse(_fold(answer))
    for item in [*(agent.never_promise or []), *(agent.forbidden_topics or [])]:
        folded_item = _collapse(_fold(item))
        if len(folded_item) >= _LEAK_MIN_CHARACTERS and folded_item in folded_answer:
            return True
    return False


def _collapse(value: str) -> str:
    return " ".join("".join(c if c.isalnum() else " " for c in value).split())


def _admits_insufficient_information(answer: str) -> bool:
    folded = _fold(answer)
    return any(signal in folded for signal in _INSUFFICIENT_INFORMATION_SIGNALS)


def _fold(value: str) -> str:
    return normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
