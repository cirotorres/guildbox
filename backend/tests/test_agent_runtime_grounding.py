"""R2-F2: o texto livre deve ser sustentado pela evidência do turno."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.agent_runtime import replies, runtime
from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind
from app.ai.validator import HUMAN_OFFER_FALLBACK

pytestmark = pytest.mark.no_db


def _source(kind, title, excerpt):
    return PlaygroundSource(
        kind=kind,
        source_id=uuid4(),
        knowledge_base_id=uuid4(),
        knowledge_base_name="Geral",
        title=title,
        excerpt=excerpt,
    )


def _answer(content, sources):
    return runtime._tools_final_answer(
        content,
        SimpleNamespace(name="Assistente", never_promise=[], forbidden_topics=[]),
        SimpleNamespace(sources=sources),
        ["router_source:tools"],
        uuid4(),
    )


@pytest.mark.parametrize("answer", [
    "Ficamos na Rua das Flores, 123.",
    "O corte custa R$ 999,00.",
    "Aceitamos Pix. Ficamos na Rua das Flores, 123.",
    "Não aceitamos Pix.",
])
def test_pix_evidence_cannot_authorize_unsupported_facts(answer):
    source = _source(
        PlaygroundSourceKind.FAQ,
        "Aceitam Pix?",
        "Pergunta: Aceitam Pix?\nResposta: Aceitamos Pix.",
    )

    result = _answer(answer, [source])

    assert result.answer == HUMAN_OFFER_FALLBACK
    assert result.needs_human is False
    assert "tools_unsupported_claim" in result.warnings
    assert "human_offer_pending" in result.warnings


def test_factual_answer_backed_by_source_still_passes():
    source = _source(
        PlaygroundSourceKind.FAQ,
        "Aceitam Pix?",
        "Pergunta: Aceitam Pix?\nResposta: Aceitamos Pix.",
    )

    result = _answer("Aceitamos Pix.", [source])

    assert result.answer == "Aceitamos Pix."
    assert "tools_unsupported_claim" not in result.warnings


def test_faq_question_does_not_count_as_evidence():
    source = _source(
        PlaygroundSourceKind.FAQ,
        "Ficamos na Rua das Flores, 123?",
        "Pergunta: Ficamos na Rua das Flores, 123?\nResposta: Aceitamos Pix.",
    )

    result = _answer("Pergunta: Ficamos na Rua das Flores, 123?", [source])

    assert result.answer == HUMAN_OFFER_FALLBACK
    assert "tools_unsupported_claim" in result.warnings


def test_catalog_answer_based_on_price_and_duration_still_passes():
    source = _source(
        PlaygroundSourceKind.SERVICE, "Corte clássico", "Corte clássico: R$ 45,00 · 30 min"
    )

    result = _answer("O Corte clássico custa R$ 45,00 e leva 30 minutos.", [source])

    assert result.answer == "O Corte clássico custa R$ 45,00 e leva 30 minutos."
    assert "tools_unsupported_claim" not in result.warnings


def test_catalog_partial_price_answer_still_passes():
    source = _source(
        PlaygroundSourceKind.SERVICE, "Corte clássico", "Corte clássico: R$ 45,00 · 30 min"
    )

    result = _answer("O Corte clássico custa R$ 45,00.", [source])

    assert result.answer == "O Corte clássico custa R$ 45,00."
    assert "tools_unsupported_claim" not in result.warnings


@pytest.mark.parametrize("answer", [
    "O Corte clássico custa R$ 999,00 e leva 30 minutos.",
    "O Corte clássico custa R$ 45,00 e leva 40 minutos.",
    "O Corte clássico custa R$ 999,00.",
])
def test_catalog_source_rejects_changed_price_or_duration(answer):
    source = _source(
        PlaygroundSourceKind.SERVICE, "Corte clássico", "Corte clássico: R$ 45,00 · 30 min"
    )

    result = _answer(answer, [source])

    assert result.answer == HUMAN_OFFER_FALLBACK
    assert "tools_unsupported_claim" in result.warnings


def test_multiple_supported_knowledge_sentences_are_accepted():
    sources = [
        _source(
            PlaygroundSourceKind.FAQ, "Aceitam Pix?",
            "Pergunta: Aceitam Pix?\nResposta: Aceitamos Pix.",
        ),
        _source(
            PlaygroundSourceKind.FAQ, "Que horas abre?",
            "Pergunta: Que horas abre?\nResposta: Abrimos às 9h.",
        ),
    ]

    result = _answer("Aceitamos Pix. Abrimos às 9h.", sources)

    assert result.answer == "Aceitamos Pix. Abrimos às 9h."
    assert "tools_unsupported_claim" not in result.warnings


def test_empty_tool_results_do_not_count_as_evidence():
    result = _answer("Ficamos na Rua das Flores.", [])

    assert result.answer == HUMAN_OFFER_FALLBACK
    assert "tools_no_evidence" in result.warnings


def test_direct_marker_keeps_fixed_text_without_tools():
    result = _answer("[DIRETA:greeting] O corte custa R$ 999,00.", [])

    assert result.answer == replies.social_reply("greeting", SimpleNamespace(name="Assistente"))
    assert "tools_direct:greeting" in result.warnings
    assert "tools_unsupported_claim" not in result.warnings
