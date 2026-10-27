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


# --- Template v2 com destinos executáveis (spec 0003 §5) -----------------


@pytest.mark.no_db
def test_default_v2_template_loads_with_targets() -> None:
    template = get_onboarding_template("default_business_v2")

    assert template.code == "default_business_v2"
    assert template.version == 2
    questions = {
        question.code: question
        for section in template.sections
        for question in section.questions
    }
    assert all(question.target is not None for question in questions.values())
    assert questions["business.public_name"].target.model_dump(exclude_none=True) == {
        "type": "company_profile",
        "field": "public_name",
    }
    assert questions["business.official_contacts"].target.field == "official_contacts"
    assert questions["policy.cancellation"].target.model_dump(exclude_none=True) == {
        "type": "knowledge",
        "kind": "policy",
        "category": "cancellation",
    }
    assert questions["agent.tone"].target.field == "communication_tone"
    assert questions["agent.emoji_usage"].target.field == "emoji_usage"
    assert [option.value for option in questions["agent.emoji_usage"].options] == [
        "none",
        "few",
        "moderate",
    ]
    assert questions["services"].target.model_dump(exclude_none=True) == {
        "type": "catalog",
        "kind": "service",
    }
    assert questions["faqs"].target.model_dump(exclude_none=True) == {
        "type": "knowledge",
        "kind": "faq",
    }


@pytest.mark.no_db
def test_v2_has_customer_policies_section_and_agent_scope() -> None:
    template = get_onboarding_template("default_business_v2")
    sections = {section.code: section for section in template.sections}

    assert list(sections) == [
        "business_identity",
        "essential_info",
        "customer_policies",
        "catalog",
        "guided_faq",
        "agent_behavior",
    ]
    assert [question.code for question in sections["customer_policies"].questions] == [
        "policy.cancellation",
        "policy.rescheduling",
        "policy.exchange_return",
        "policy.warranty",
        "policy.delay",
        "policy.other",
    ]
    assert all(
        question.type == "long_text" and question.max_length == 1000 and not question.required
        for question in sections["customer_policies"].questions
    )
    assert {code: section.scope for code, section in sections.items()} == {
        "business_identity": "company",
        "essential_info": "company",
        "customer_policies": "company",
        "catalog": "company",
        "guided_faq": "company",
        "agent_behavior": "agent",
    }


def _write_template(tmp_path, target: dict, *, scope: str = "company") -> None:
    import json

    (tmp_path / "broken_template.json").write_text(
        json.dumps(
            {
                "code": "broken_template",
                "version": 2,
                "title": "Quebrado",
                "sections": [
                    {
                        "code": "only",
                        "title": "Única",
                        "scope": scope,
                        "questions": [
                            {
                                "code": "q1",
                                "label": "Pergunta",
                                "type": "short_text",
                                "target": target,
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("target", "scope"),
    [
        ({"type": "company_profile", "field": "campo_inexistente"}, "company"),
        ({"type": "agent", "field": "salario"}, "agent"),
        ({"type": "knowledge", "kind": "policy", "category": "reembolso"}, "company"),
        ({"type": "knowledge", "kind": "rule"}, "company"),
        ({"type": "catalog", "kind": "combo"}, "company"),
        ({"type": "agent", "field": "communication_tone"}, "company"),
        ({"type": "company_profile", "field": "public_name"}, "agent"),
    ],
)
def test_template_with_unknown_target_field_fails(tmp_path, monkeypatch, target, scope) -> None:
    from pydantic import ValidationError

    from app.knowledge import onboarding_templates

    _write_template(tmp_path, target, scope=scope)
    monkeypatch.setattr(onboarding_templates, "TEMPLATES_DIR", tmp_path)
    onboarding_templates.get_onboarding_template.cache_clear()
    try:
        with pytest.raises(ValidationError):
            onboarding_templates.get_onboarding_template("broken_template")
    finally:
        onboarding_templates.get_onboarding_template.cache_clear()


@pytest.mark.no_db
def test_v2_template_requires_target_on_every_question(tmp_path, monkeypatch) -> None:
    import json

    from pydantic import ValidationError

    from app.knowledge import onboarding_templates

    _write_template(tmp_path, {"type": "company_profile", "field": "public_name"})
    payload = json.loads((tmp_path / "broken_template.json").read_text(encoding="utf-8"))
    del payload["sections"][0]["questions"][0]["target"]
    (tmp_path / "broken_template.json").write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(onboarding_templates, "TEMPLATES_DIR", tmp_path)
    onboarding_templates.get_onboarding_template.cache_clear()
    try:
        with pytest.raises(ValidationError):
            onboarding_templates.get_onboarding_template("broken_template")
    finally:
        onboarding_templates.get_onboarding_template.cache_clear()
