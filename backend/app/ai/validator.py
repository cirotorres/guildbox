"""Validação determinística mínima antes de devolver uma resposta do Playground."""

from __future__ import annotations

from dataclasses import dataclass
from unicodedata import normalize

SAFE_FALLBACK = (
    "Não encontrei informação suficiente nas bases associadas a este "
    "Funcionário Virtual. Vou solicitar atendimento humano para continuar "
    "com segurança."
)
HANDOFF_MARKER = "[NEEDS_HUMAN]"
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
        return ValidatedAnswer(SAFE_FALLBACK, True, "insufficient_knowledge")

    cleaned = answer.strip()
    if not cleaned or len(cleaned) > max_characters:
        return ValidatedAnswer(SAFE_FALLBACK, True, "answer_rejected")
    marked_for_handoff = cleaned.startswith(HANDOFF_MARKER)
    if marked_for_handoff:
        cleaned = cleaned.removeprefix(HANDOFF_MARKER).strip()
    if marked_for_handoff or _admits_insufficient_information(cleaned):
        if not cleaned:
            cleaned = SAFE_FALLBACK
        elif "atendimento humano" not in _fold(cleaned):
            cleaned = (
                f"{cleaned} Vou solicitar atendimento humano para continuar "
                "com segurança."
            )
        if len(cleaned) > max_characters:
            cleaned = SAFE_FALLBACK
        return ValidatedAnswer(cleaned, True, "insufficient_knowledge")
    return ValidatedAnswer(cleaned, False)


def _admits_insufficient_information(answer: str) -> bool:
    folded = _fold(answer)
    return any(signal in folded for signal in _INSUFFICIENT_INFORMATION_SIGNALS)


def _fold(value: str) -> str:
    return normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
