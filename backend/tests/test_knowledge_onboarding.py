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


FULL_V2_ANSWERS = {
    "business.public_name": "Barbearia Vintage",
    "business.segment": "barbearia",
    "business.short_description": "Atendimento masculino com hora marcada.",
    "business.main_offers": ["cortes", "barba", "tratamentos capilares"],
    "business.differentiators": ["profissionais experientes"],
    "business.not_served": ["atendimento domiciliar"],
    "business.address": "Rua das Acácias, 128",
    "business.reference_point": "em frente à Praça do Relógio",
    "business.service_hours": "Segunda a sexta, das 08h às 19h.",
    "business.holidays": "Fechado em feriados nacionais.",
    "business.payment_methods": ["PIX", "cartão de crédito"],
    "business.parking_or_access": "Temos duas vagas rotativas.",
    "business.official_contacts": "WhatsApp (85) 99999-0000\ncontato@vintage.com",
    "policy.cancellation": "Cancelamentos com 24h de antecedência não têm custo.",
    "policy.delay": "Atrasos acima de 15 minutos exigem reagendamento.",
    "policy.warranty": "   ",
    "agent.tone": "cordial, simples e objetivo",
    "agent.emoji_usage": "few",
    "agent.disclosure": "Sou a assistente virtual da Barbearia Vintage.",
    "agent.handoff_rules": ["cliente irritado", "pedido fora do escopo"],
    "agent.never_promise": ["resultado garantido"],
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


def _v2_template():
    return get_onboarding_template("default_business_v2")


@pytest.mark.no_db
def test_preview_routes_answers_by_target() -> None:
    preview = build_onboarding_preview(FULL_V2_ANSWERS, _v2_template())

    assert preview.template_code == "default_business_v2"
    assert preview.template_version == 2
    assert preview.company_profile["public_name"] == "Barbearia Vintage"
    assert preview.company_profile["main_offers"] == ["cortes", "barba", "tratamentos capilares"]
    assert preview.company_profile["not_served"] == ["atendimento domiciliar"]
    assert preview.company_profile["official_contacts"] == [
        "WhatsApp (85) 99999-0000",
        "contato@vintage.com",
    ]
    assert preview.company_profile["service_hours"] == "Segunda a sexta, das 08h às 19h."
    assert [
        (policy.source_code, policy.title, policy.category) for policy in preview.policies
    ] == [
        ("policy.cancellation", "Cancelamento", "cancellation"),
        ("policy.delay", "Atrasos", "delay"),
    ]
    assert preview.policies[0].content.startswith("Cancelamentos com 24h")
    assert [faq.source_code for faq in preview.faqs] == ["faqs.1"]
    assert preview.services[0].name == "Corte clássico"
    assert preview.services[0].price_mode == PriceMode.FIXED
    assert preview.services[0].price_amount == Decimal("45.00")
    assert preview.services[0].requires_scheduling is True
    assert preview.products[0].name == "Pomada modeladora"
    assert preview.agent_behavior == {
        "communication_tone": "cordial, simples e objetivo",
        "emoji_usage": "few",
        "disclosure": "Sou a assistente virtual da Barbearia Vintage.",
        "handoff_rules": ["cliente irritado", "pedido fora do escopo"],
        "never_promise": ["resultado garantido"],
    }
    assert not hasattr(preview, "rules")


@pytest.mark.no_db
def test_preview_has_no_synthetic_identity_faq() -> None:
    preview = build_onboarding_preview(FULL_V2_ANSWERS, _v2_template())

    assert not any(faq.source_code.startswith("business.") for faq in preview.faqs)
    assert all(faq.source_code.startswith("faqs.") for faq in preview.faqs)


@pytest.mark.no_db
def test_preview_completion_score_formula() -> None:
    complete = build_onboarding_preview(FULL_V2_ANSWERS, _v2_template())
    partial = build_onboarding_preview(
        {
            "business.public_name": "Loja",
            "business.service_hours": "9h às 18h",
            "policy.other": "Menores acompanhados.",
            "services": [{"name": "Consulta"}],
        },
        _v2_template(),
    )
    empty = build_onboarding_preview({}, _v2_template())

    assert complete.completion_score == 100
    # (15 + 15) x 0,7 = 21; política 10; catálogo 10; sem FAQ.
    assert partial.completion_score == 41
    assert empty.completion_score == 0
    assert "Nenhuma FAQ foi gerada a partir das respostas." in empty.skipped
    assert "Nenhuma política foi gerada a partir das respostas." in empty.skipped


@pytest.mark.no_db
def test_preview_normalizes_legacy_emoji_answer_and_drops_values_above_limits() -> None:
    preview = build_onboarding_preview(
        {
            "business.public_name": "x" * 121,
            "business.segment": "barbearia",
            "agent.emoji_usage": "usar poucos emojis quando fizer sentido",
        },
        _v2_template(),
    )

    assert "public_name" not in preview.company_profile
    assert preview.company_profile == {"segment": "barbearia"}
    assert any("Nome" in message for message in preview.skipped)
    assert preview.agent_behavior == {"emoji_usage": "few"}


@pytest.mark.no_db
def test_v1_answers_are_routed_by_question_code() -> None:
    preview = build_onboarding_preview(
        {"business.public_name": "Empresa Teste", "agent.tone": "acolhedor e consultivo"},
        get_onboarding_template("default_business_v1"),
    )

    assert preview.template_code == "default_business_v1"
    assert preview.company_profile == {"public_name": "Empresa Teste"}
    assert preview.agent_behavior == {"communication_tone": "acolhedor e consultivo"}
    assert preview.faqs == []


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
