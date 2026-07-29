"""Validação determinística mínima antes de devolver uma resposta do Playground."""

from __future__ import annotations

from dataclasses import dataclass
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
    return ValidatedAnswer(cleaned, False)


def _admits_insufficient_information(answer: str) -> bool:
    folded = _fold(answer)
    return any(signal in folded for signal in _INSUFFICIENT_INFORMATION_SIGNALS)


def _fold(value: str) -> str:
    return normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
