"""Onboarding interno de conhecimento."""

from decimal import Decimal

import pytest

from app.knowledge.models import PriceMode
from app.knowledge.onboarding import build_onboarding_preview
from app.knowledge.onboarding_templates import get_onboarding_template


@pytest.mark.no_db
def test_default_onboarding_template_is_valid_and_has_stable_codes() -> None:
    template = get_onboarding_template("default_business_v1")

    assert template.code == "default_business_v1"
    assert template.version == 1
    assert [section.code for section in template.sections] == [
        "business_identity",
        "essential_info",
        "agent_behavior",
        "catalog",
        "guided_faq",
    ]
    question_codes = [
        question.code
        for section in template.sections
        for question in section.questions
    ]
    assert "business.public_name" in question_codes
    assert "agent.handoff_rules" in question_codes
    assert "services" in question_codes
    assert len(question_codes) == len(set(question_codes))


@pytest.mark.no_db
def test_build_onboarding_preview_generates_core_faqs_rules_and_catalog() -> None:
    preview = build_onboarding_preview(
        {
            "business.public_name": "Barbearia Vintage",
            "business.segment": "barbearia",
            "business.short_description": "Atendimento masculino com hora marcada.",
            "business.main_offers": ["cortes", "barba", "tratamentos capilares"],
            "business.address": "Rua das Acácias, 128",
            "business.reference_point": "em frente à Praça do Relógio",
            "business.service_hours": "Segunda a sexta, das 08h às 19h.",
            "business.payment_methods": ["PIX", "cartão de crédito"],
            "business.parking_or_access": "Temos duas vagas rotativas.",
            "agent.tone": "cordial, simples e objetivo",
            "agent.handoff_rules": ["cliente irritado", "pedido fora do escopo"],
            "services": [
                {
                    "name": "Corte clássico",
                    "description": "Corte masculino tradicional.",
                    "category": "Corte",
                    "preco": "45,00",
                    "duracao_minutos": 45,
                    "exige_agendamento": True,
                }
            ],
            "products": [
                {
                    "name": "Pomada modeladora",
                    "description": "Finalizador para cabelo.",
                    "preco": 39.9,
                    "unidade": "unidade",
                }
            ],
            "faqs": [
                {
                    "pergunta": "Atende criança?",
                    "resposta": "Atendemos crianças a partir de 4 anos.",
                }
            ],
        }
    )

    assert preview.completion_score == 100
    assert {faq.source_code for faq in preview.faqs} >= {
        "business.identity",
        "business.address",
        "business.service_hours",
        "business.payment_methods",
        "business.parking_or_access",
        "faqs.1",
    }
    assert {rule.source_code for rule in preview.rules} == {
        "agent.tone",
        "agent.boundaries",
    }
    assert preview.services[0].name == "Corte clássico"
    assert preview.services[0].price_mode == PriceMode.FIXED
    assert preview.services[0].price_amount == Decimal("45.00")
    assert preview.services[0].requires_scheduling is True
    assert preview.products[0].name == "Pomada modeladora"


@pytest.mark.no_db
def test_build_onboarding_preview_keeps_sparse_answers_reviewable() -> None:
    preview = build_onboarding_preview({"business.public_name": "Empresa Teste"})

    assert preview.completion_score < 100
    assert preview.faqs[0].source_code == "business.identity"
    assert "Nenhuma regra foi gerada a partir das respostas." in preview.skipped
