"""Geração de preview para o onboarding interno de conhecimento.

Este módulo não grava nada no banco. Ele transforma respostas guiadas do
onboarding em conteúdo revisável, roteado pelo `target` de cada pergunta do
template: Perfil da Empresa, políticas, FAQs, catálogo e comportamento do
Agent (spec 0003 §6).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from typing import Any

from pydantic import ValidationError

from app.agents.models import EmojiUsage
from app.agents.schemas import AgentUpdate
from app.companies.profile import (
    PROFILE_FIELD_LABELS,
    PROFILE_FIELDS,
    PROFILE_LIST_FIELDS,
    profile_completion,
)
from app.companies.schemas import CompanyProfileUpdate
from app.knowledge.models import AvailabilityStatus, PolicyCategory, PriceMode
from app.knowledge.onboarding_templates import (
    OnboardingQuestionDefinition,
    OnboardingTarget,
    OnboardingTemplateDefinition,
    get_onboarding_template,
)
from app.knowledge.schemas import (
    KnowledgeOnboardingPreviewCatalogItem,
    KnowledgeOnboardingPreviewFAQ,
    KnowledgeOnboardingPreviewOut,
    KnowledgeOnboardingPreviewPolicy,
)

DEFAULT_TEMPLATE_CODE = "default_business_v2"
DEFAULT_TEMPLATE_VERSION = 2

POLICY_CATEGORY_TITLES: dict[PolicyCategory, str] = {
    PolicyCategory.CANCELLATION: "Cancelamento",
    PolicyCategory.RESCHEDULING: "Reagendamento",
    PolicyCategory.EXCHANGE_RETURN: "Trocas e devoluções",
    PolicyCategory.WARRANTY: "Garantia",
    PolicyCategory.DELAY: "Atrasos",
    PolicyCategory.PAYMENT: "Pagamento",
    PolicyCategory.OTHER: "Outras políticas",
}
_AGENT_LIST_FIELDS = frozenset({"handoff_rules", "forbidden_topics", "never_promise"})
_AGENT_FIELD_LABELS = {
    "communication_tone": "Tom de comunicação",
    "emoji_usage": "Uso de emojis",
    "disclosure": "Identificação",
    "handoff_rules": "Quando chamar humano",
    "forbidden_topics": "Assuntos proibidos",
    "never_promise": "Nunca prometer",
}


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


def _faq_items(answers: dict[str, Any], code: str) -> list[KnowledgeOnboardingPreviewFAQ]:
    faqs: list[KnowledgeOnboardingPreviewFAQ] = []
    for index, raw in enumerate(answers.get(code) or [], start=1):
        if not isinstance(raw, dict):
            continue
        question = _clean(raw.get("question") or raw.get("pergunta"))
        answer = _clean(raw.get("answer") or raw.get("resposta"))
        if question and answer:
            faqs.append(
                KnowledgeOnboardingPreviewFAQ(
                    source_code=f"{code}.{index}", question=question, answer=answer
                )
            )
    return faqs


def _emoji_usage(value: str | None) -> str | None:
    """Aceita `none|few|moderate` e os rótulos livres usados pelo template v1."""
    if value is None:
        return None
    lowered = value.casefold()
    if lowered in set(EmojiUsage):
        return lowered
    if "não usar" in lowered or "nao usar" in lowered:
        return EmojiUsage.NONE.value
    if "pouc" in lowered:
        return EmojiUsage.FEW.value
    if "moderad" in lowered:
        return EmojiUsage.MODERATE.value
    return None


def _routed_questions(
    template: OnboardingTemplateDefinition,
) -> list[tuple[OnboardingQuestionDefinition, OnboardingTarget]]:
    """Perguntas com destino; templates sem `target` (v1) usam o atual por `code`."""
    questions = [question for section in template.sections for question in section.questions]
    if all(question.target is None for question in questions):
        current = get_onboarding_template(DEFAULT_TEMPLATE_CODE)
        targets = {
            question.code: question.target
            for section in current.sections
            for question in section.questions
        }
        return [
            (question, targets[question.code])
            for question in questions
            if question.code in targets
        ]
    return [(question, question.target) for question in questions if question.target is not None]


def _validated(
    values: dict[str, Any], model: type, labels: dict[str, str], skipped: list[str]
) -> dict[str, Any]:
    """Descarta campos que não passam nos limites da API e registra o motivo."""
    remaining = dict(values)
    while remaining:
        try:
            model.model_validate(remaining)
            return remaining
        except ValidationError as exc:
            invalid = {error["loc"][0] for error in exc.errors() if error["loc"]}
            if not invalid & set(remaining):
                return {}
            for field in sorted(invalid & set(remaining)):
                remaining.pop(field)
                skipped.append(
                    f"{labels.get(field, field)}: resposta fora dos limites, não aplicada."
                )
    return remaining


def build_onboarding_preview(
    answers: dict[str, Any], template: OnboardingTemplateDefinition
) -> KnowledgeOnboardingPreviewOut:
    """Converte respostas do onboarding em conteúdo publicável, por destino."""
    company_profile: dict[str, Any] = {}
    agent_behavior: dict[str, Any] = {}
    policies: list[KnowledgeOnboardingPreviewPolicy] = []
    faqs: list[KnowledgeOnboardingPreviewFAQ] = []
    services: list[KnowledgeOnboardingPreviewCatalogItem] = []
    products: list[KnowledgeOnboardingPreviewCatalogItem] = []
    skipped: list[str] = []

    for question, target in _routed_questions(template):
        code = question.code
        if target.type == "company_profile":
            field = target.field or ""
            if field in PROFILE_LIST_FIELDS:
                value = _answer_list(answers, code)
            else:
                value = _answer(answers, code)
            if value:
                company_profile[field] = value
        elif target.type == "agent":
            field = target.field or ""
            if field in _AGENT_LIST_FIELDS:
                value = _answer_list(answers, code)
            elif field == "emoji_usage":
                raw = _answer(answers, code)
                value = _emoji_usage(raw)
                if raw and value is None:
                    skipped.append(
                        f"{_AGENT_FIELD_LABELS[field]}: opção desconhecida, não aplicada."
                    )
            else:
                value = _answer(answers, code)
            if value:
                agent_behavior[field] = value
        elif target.type == "knowledge" and target.kind == "policy":
            if content := _answer(answers, code):
                category = PolicyCategory(target.category)
                policies.append(
                    KnowledgeOnboardingPreviewPolicy(
                        source_code=code,
                        title=POLICY_CATEGORY_TITLES[category],
                        content=content,
                        category=category,
                    )
                )
        elif target.type == "knowledge":
            faqs.extend(_faq_items(answers, code))
        elif target.kind == "service":
            services.extend(_service_or_product_items(answers, key=code, kind="service"))
        else:
            products.extend(_service_or_product_items(answers, key=code, kind="product"))

    company_profile = _validated(
        company_profile, CompanyProfileUpdate, PROFILE_FIELD_LABELS, skipped
    )
    agent_behavior = _validated(agent_behavior, AgentUpdate, _AGENT_FIELD_LABELS, skipped)

    predicted = SimpleNamespace(
        **{
            field: company_profile.get(field, [] if field in PROFILE_LIST_FIELDS else None)
            for field in PROFILE_FIELDS
        }
    )
    completion_score = round(profile_completion(predicted) * 0.7)
    completion_score += 10 if policies else 0
    completion_score += 10 if faqs else 0
    completion_score += 10 if services or products else 0

    if not faqs:
        skipped.append("Nenhuma FAQ foi gerada a partir das respostas.")
    if not policies:
        skipped.append("Nenhuma política foi gerada a partir das respostas.")

    return KnowledgeOnboardingPreviewOut(
        template_code=template.code,
        template_version=template.version,
        completion_score=completion_score,
        company_profile=company_profile,
        policies=policies,
        faqs=faqs,
        products=products,
        services=services,
        agent_behavior=agent_behavior,
        skipped=skipped,
    )
