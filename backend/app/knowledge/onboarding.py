"""Geração de preview para o onboarding interno de conhecimento.

Este módulo não grava nada no banco. Ele transforma respostas guiadas do
onboarding em itens estruturados que podem ser revisados antes da publicação.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from app.knowledge.models import AvailabilityStatus, PriceMode
from app.knowledge.schemas import (
    KnowledgeOnboardingPreviewCatalogItem,
    KnowledgeOnboardingPreviewFAQ,
    KnowledgeOnboardingPreviewOut,
    KnowledgeOnboardingPreviewRule,
)

DEFAULT_TEMPLATE_CODE = "default_business_v1"
DEFAULT_TEMPLATE_VERSION = 1


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _answer(answers: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = answers.get(key)
        if cleaned := _clean(value):
            return cleaned
    return None


def _answer_list(answers: dict[str, Any], *keys: str) -> list[str]:
    for key in keys:
        value = answers.get(key)
        if value is None:
            continue
        if isinstance(value, list):
            return [cleaned for item in value if (cleaned := _clean(item))]
        if cleaned := _clean(value):
            return [part.strip() for part in cleaned.splitlines() if part.strip()]
    return []


def _decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def _int(value: Any) -> int | None:
    """Converte valores em inteiro com limpeza tolerante.

    - Retorna `None` para `None` ou string vazia.
    - Aceita strings com vírgula ou ponto como separador decimal,
      mas só aceita quando o número for inteiro (ex: "45", "45.0", "45,0").
    - Em qualquer falha de conversão retorna `None`.
    """
    if value in (None, ""):
        return None
    try:
        s = str(value).strip()
        if not s:
            return None
        s_norm = s.replace(",", ".")
        if "." in s_norm:
            d = Decimal(s_norm)
            if d == d.to_integral_value():
                return int(d)
            return None
        return int(s_norm)
    except (InvalidOperation, ValueError):
        return None


def _availability(value: Any) -> AvailabilityStatus:
    cleaned = (_clean(value) or "").lower()
    if cleaned in {"unavailable", "indisponivel", "indisponível"}:
        return AvailabilityStatus.UNAVAILABLE
    if cleaned in {"on_request", "sob_consulta", "sob consulta"}:
        return AvailabilityStatus.ON_REQUEST
    return AvailabilityStatus.AVAILABLE


def _price_mode(price_amount: Decimal | None, raw_mode: Any) -> PriceMode:
    cleaned = (_clean(raw_mode) or "").lower()
    if cleaned in {"starting_at", "a_partir_de", "a partir de"}:
        return PriceMode.STARTING_AT
    if cleaned in {"fixed", "fixo"} and price_amount is not None:
        return PriceMode.FIXED
    if cleaned in {"on_request", "sob_consulta", "sob consulta"}:
        return PriceMode.ON_REQUEST
    return PriceMode.FIXED if price_amount is not None else PriceMode.ON_REQUEST


def _service_or_product_items(
    answers: dict[str, Any], *, key: str, kind: str
) -> list[KnowledgeOnboardingPreviewCatalogItem]:
    raw_items = answers.get(key)
    if not isinstance(raw_items, list):
        return []
    items: list[KnowledgeOnboardingPreviewCatalogItem] = []
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            continue
        name = _clean(raw.get("name") or raw.get("nome"))
        if not name:
            continue
        price_amount = _decimal(raw.get("price_amount") or raw.get("preco"))
        items.append(
            KnowledgeOnboardingPreviewCatalogItem(
                source_code=f"{key}.{index}",
                kind=kind,  # type: ignore[arg-type]
                name=name,
                description=_clean(raw.get("description") or raw.get("descricao")),
                category=_clean(raw.get("category") or raw.get("categoria")),
                price_mode=_price_mode(price_amount, raw.get("price_mode")),
                price_amount=price_amount,
                currency=(_clean(raw.get("currency") or raw.get("moeda")) or "BRL").upper(),
                availability=_availability(raw.get("availability")),
                notes=_clean(raw.get("notes") or raw.get("observacoes")),
                sku=_clean(raw.get("sku")),
                unit=_clean(raw.get("unit") or raw.get("unidade")),
                duration_minutes=_int(
                    raw.get("duration_minutes") or raw.get("duracao_minutos")
                ),
                requires_scheduling=bool(
                    raw.get("requires_scheduling") or raw.get("exige_agendamento")
                ),
            )
        )
    return items


def build_onboarding_preview(
    answers: dict[str, Any],
    *,
    template_code: str = DEFAULT_TEMPLATE_CODE,
    template_version: int = DEFAULT_TEMPLATE_VERSION,
) -> KnowledgeOnboardingPreviewOut:
    """Converte respostas do onboarding em conteúdo publicável."""

    rules: list[KnowledgeOnboardingPreviewRule] = []
    faqs: list[KnowledgeOnboardingPreviewFAQ] = []
    skipped: list[str] = []

    public_name = _answer(answers, "business.public_name", "public_name", "nome_publico")
    segment = _answer(answers, "business.segment", "segment", "segmento")
    description = _answer(
        answers,
        "business.short_description",
        "short_description",
        "descricao_curta",
    )
    offers = _answer_list(answers, "business.main_offers", "main_offers", "ofertas")
    differentials = _answer_list(
        answers,
        "business.differentiators",
        "differentiators",
        "diferenciais",
    )
    not_served = _answer_list(
        answers,
        "business.not_served",
        "not_served",
        "nao_atende",
    )

    if public_name or segment or description or offers:
        answer_parts = []
        if public_name:
            answer_parts.append(f"Somos {public_name}.")
        if segment:
            answer_parts.append(f"Atuamos no segmento de {segment}.")
        if description:
            answer_parts.append(description)
        if offers:
            answer_parts.append("Principais ofertas: " + ", ".join(offers) + ".")
        if differentials:
            answer_parts.append("Diferenciais: " + ", ".join(differentials) + ".")
        faqs.append(
            KnowledgeOnboardingPreviewFAQ(
                source_code="business.identity",
                question="Quem é a empresa e o que ela oferece?",
                answer=" ".join(answer_parts),
            )
        )

    address = _answer(answers, "business.address", "address", "endereco")
    reference = _answer(
        answers,
        "business.reference_point",
        "reference_point",
        "ponto_referencia",
    )
    if address:
        answer = address
        if reference:
            answer = f"{answer}. Ponto de referência: {reference}."
        faqs.append(
            KnowledgeOnboardingPreviewFAQ(
                source_code="business.address",
                question="Qual é o endereço da empresa?",
                answer=answer,
            )
        )

    service_hours = _answer(
        answers,
        "business.service_hours",
        "service_hours",
        "horario_atendimento",
    )
    holidays = _answer(
        answers,
        "business.holidays",
        "holidays",
        "feriados",
    )
    if service_hours:
        answer = service_hours
        if holidays:
            answer = f"{answer}. Em feriados: {holidays}."
        faqs.append(
            KnowledgeOnboardingPreviewFAQ(
                source_code="business.service_hours",
                question="Qual é o horário de atendimento?",
                answer=answer,
            )
        )

    payments = _answer_list(
        answers,
        "business.payment_methods",
        "payment_methods",
        "formas_pagamento",
    )
    if payments:
        faqs.append(
            KnowledgeOnboardingPreviewFAQ(
                source_code="business.payment_methods",
                question="Quais formas de pagamento são aceitas?",
                answer="Aceitamos " + ", ".join(payments) + ".",
            )
        )

    parking = _answer(
        answers,
        "business.parking_or_access",
        "parking_or_access",
        "estacionamento_acesso",
    )
    if parking:
        faqs.append(
            KnowledgeOnboardingPreviewFAQ(
                source_code="business.parking_or_access",
                question="Existe estacionamento ou alguma orientação de acesso?",
                answer=parking,
            )
        )

    tone = _answer(answers, "agent.tone", "tone", "tom")
    emoji_usage = _answer(answers, "agent.emoji_usage", "emoji_usage", "uso_emojis")
    disclosure = _answer(
        answers,
        "agent.disclosure",
        "disclosure",
        "identificacao_assistente",
    )
    if tone or emoji_usage or disclosure:
        instruction_parts = []
        if tone:
            instruction_parts.append(f"Tom: {tone}.")
        if emoji_usage:
            instruction_parts.append(f"Uso de emojis: {emoji_usage}.")
        if disclosure:
            instruction_parts.append(f"Identificação: {disclosure}.")
        rules.append(
            KnowledgeOnboardingPreviewRule(
                source_code="agent.tone",
                title="Tom de atendimento",
                instruction=" ".join(instruction_parts),
                priority=10,
            )
        )

    handoff = _answer_list(
        answers,
        "agent.handoff_rules",
        "handoff_rules",
        "quando_chamar_humano",
    )
    forbidden = _answer_list(
        answers,
        "agent.forbidden_topics",
        "forbidden_topics",
        "assuntos_proibidos",
    )
    never_promise = _answer_list(
        answers,
        "agent.never_promise",
        "never_promise",
        "nunca_prometer",
    )
    if handoff or forbidden or never_promise or not_served:
        instruction_parts = []
        if handoff:
            instruction_parts.append("Chame humano quando: " + "; ".join(handoff) + ".")
        if not_served:
            instruction_parts.append("Não ofereça: " + "; ".join(not_served) + ".")
        if forbidden:
            instruction_parts.append(
                "Não responda sobre: " + "; ".join(forbidden) + "."
            )
        if never_promise:
            instruction_parts.append("Nunca prometa: " + "; ".join(never_promise) + ".")
        rules.append(
            KnowledgeOnboardingPreviewRule(
                source_code="agent.boundaries",
                title="Limites e transferência humana",
                instruction=" ".join(instruction_parts),
                priority=20,
            )
        )

    for index, raw in enumerate(answers.get("faqs") or [], start=1):
        if not isinstance(raw, dict):
            continue
        question = _clean(raw.get("question") or raw.get("pergunta"))
        answer = _clean(raw.get("answer") or raw.get("resposta"))
        if question and answer:
            faqs.append(
                KnowledgeOnboardingPreviewFAQ(
                    source_code=f"faqs.{index}",
                    question=question,
                    answer=answer,
                )
            )

    services = _service_or_product_items(answers, key="services", kind="service")
    products = _service_or_product_items(answers, key="products", kind="product")

    essential_groups = [
        bool(public_name or segment or description),
        bool(address),
        bool(service_hours),
        bool(offers or services or products),
        bool(rules),
        bool(faqs),
    ]
    completion_score = round(sum(essential_groups) / len(essential_groups) * 100)

    if not faqs:
        skipped.append("Nenhuma FAQ foi gerada a partir das respostas.")
    if not rules:
        skipped.append("Nenhuma regra foi gerada a partir das respostas.")

    return KnowledgeOnboardingPreviewOut(
        template_code=template_code,
        template_version=template_version,
        completion_score=completion_score,
        rules=rules,
        faqs=faqs,
        products=products,
        services=services,
        skipped=skipped,
    )
