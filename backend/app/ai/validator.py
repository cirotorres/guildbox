"""Validação determinística mínima antes de devolver uma resposta do Playground."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from unicodedata import normalize

from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind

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


def supported_by_tool_sources(answer: str, sources: Sequence[PlaygroundSource]) -> bool:
    """Exige prova textual verificável para CADA frase factual no modo tools.

    A validação é deliberadamente extrativa: paráfrases arbitrárias não podem
    ser comprovadas de forma determinística. O catálogo aceita somente o
    formato derivado diretamente do preço e duração presentes na fonte.
    """
    if not sources or not answer.strip():
        return False
    supported: set[str] = set()
    for source in sources:
        supported.update(_source_statements(source))
    return all(_normalized_claim(claim) in supported for claim in _sentences(answer))


def _source_statements(source: PlaygroundSource) -> set[str]:
    excerpt = source.excerpt
    if source.kind == PlaygroundSourceKind.FAQ and excerpt.startswith("Pergunta:"):
        # retrieval.py inclui pergunta e resposta no mesmo excerpt. Só o
        # conteúdo após "Resposta:" pode sustentar afirmações do agente.
        faq = re.fullmatch(r"Pergunta: [^\n]+\nResposta: (.+)", excerpt, flags=re.DOTALL)
        if faq is None:
            return set()
        excerpt = faq.group(1)
    statements = [_normalized_claim(excerpt)]
    statements.extend(_normalized_claim(part) for part in _sentences(excerpt))
    if source.kind in (PlaygroundSourceKind.SERVICE, PlaygroundSourceKind.PRODUCT):
        prefix = f"{source.title}: "
        if source.excerpt.startswith(prefix):
            details = source.excerpt[len(prefix):]
            price, separator, duration = details.partition(" · ")
            # Somente preço fixo. "a partir de" e "sob consulta" não
            # permitem afirmar que o item custa um valor exato.
            if re.fullmatch(r"(?:R\$|[A-Z]{3}) \d[\d.]*,\d{2}", price):
                statements.append(_normalized_claim(f"O {source.title} custa {price}."))
                if separator and source.kind == PlaygroundSourceKind.SERVICE and re.fullmatch(
                    r"\d+ min", duration
                ):
                    minutes = duration.removesuffix(" min")
                    statements.append(_normalized_claim(
                        f"O {source.title} custa {price} e leva {minutes} minutos."
                    ))
    return {item for item in statements if item}


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def _normalized_claim(text: str) -> str:
    return " ".join(normalize("NFKC", text).casefold().split()).removesuffix(".")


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
