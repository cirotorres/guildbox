"""Perfil da Empresa: fatos institucionais compartilhados por todos os Agents.

O Perfil pertence à Company (D3 da spec 0001). Ajustes de um Agent específico
ficam no Agent (`profile_extra_context`, `profile_excluded_fields`) e nunca
alteram o Perfil.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.companies.models import Company, CompanyProfile
from app.core.database import commit_or_flush

# Ordem canônica: define a ordem de renderização e a lista fechada aceita em
# `Agent.profile_excluded_fields`.
PROFILE_FIELDS: tuple[str, ...] = (
    "public_name",
    "segment",
    "short_description",
    "main_offers",
    "differentiators",
    "not_served",
    "address",
    "reference_point",
    "service_hours",
    "holidays",
    "payment_methods",
    "parking_or_access",
    "official_contacts",
)
PROFILE_LIST_FIELDS: frozenset[str] = frozenset(
    {
        "main_offers",
        "differentiators",
        "not_served",
        "payment_methods",
        "official_contacts",
    }
)
PROFILE_FIELD_LABELS: dict[str, str] = {
    "public_name": "Nome",
    "segment": "Segmento",
    "short_description": "Descrição",
    "main_offers": "Principais ofertas",
    "differentiators": "Diferenciais",
    "not_served": "Não atendemos",
    "address": "Endereço",
    "reference_point": "Ponto de referência",
    "service_hours": "Horário de atendimento",
    "holidays": "Feriados",
    "payment_methods": "Formas de pagamento",
    "parking_or_access": "Estacionamento ou acesso",
    "official_contacts": "Contatos oficiais",
}
# Fontes do índice estruturado: no máximo quatro, nunca vazias (SPEC 0003 §1).
PROFILE_SECTIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "identidade",
        "identidade",
        (
            "public_name",
            "segment",
            "short_description",
            "main_offers",
            "differentiators",
            "not_served",
        ),
    ),
    ("localizacao", "localização", ("address", "reference_point", "parking_or_access")),
    ("atendimento", "atendimento", ("service_hours", "holidays", "official_contacts")),
    ("pagamento", "pagamento", ("payment_methods",)),
)
PROFILE_SECTION_TITLE_PREFIX = "Perfil da empresa: "
PROFILE_COMPLETION_WEIGHTS: dict[str, int] = {
    "public_name": 15,
    "segment": 10,
    "short_description": 15,
    "main_offers": 15,
    "address": 10,
    "service_hours": 15,
    "payment_methods": 10,
    "official_contacts": 5,
    "differentiators": 5,
}


def get_or_create_profile(db: Session, company: Company) -> CompanyProfile:
    """Devolve o Perfil da Company, criando-o vazio na primeira leitura."""
    profile = db.get(CompanyProfile, company.id)
    if profile is not None:
        return profile
    profile = CompanyProfile(company_id=company.id)
    for field in PROFILE_LIST_FIELDS:
        setattr(profile, field, [])
    db.add(profile)
    commit_or_flush(db)
    db.refresh(profile)
    return profile


def update_profile(db: Session, company: Company, data: Any) -> CompanyProfile:
    """Substitui o Perfil (PUT): campo omitido vira nulo ou lista vazia."""
    return _apply(db, company, data.model_dump())


def merge_profile(db: Session, company: Company, values: dict[str, Any]) -> CompanyProfile:
    """Preenche o Perfil sem apagar o que já existe (publicação do onboarding).

    Campo ausente, nulo, vazio ou lista vazia não sobrescreve o valor atual.
    """
    return _apply(db, company, values, merge=True)


def profile_completion(profile: Any) -> int:
    """Pontuação de 0 a 100 pelos pesos da spec 0003 §1."""
    return sum(
        weight
        for field, weight in PROFILE_COMPLETION_WEIGHTS.items()
        if _is_filled(getattr(profile, field, None))
    )


def missing_completion_fields(profile: Any) -> list[str]:
    """Campos que pontuam na completude e ainda estão vazios, na ordem dos pesos."""
    return [
        field
        for field in PROFILE_COMPLETION_WEIGHTS
        if not _is_filled(getattr(profile, field, None))
    ]


def render_profile_text(profile: Any, fields: tuple[str, ...] = PROFILE_FIELDS) -> str:
    """Uma linha `Rótulo: valor` por campo preenchido, em pt-BR."""
    lines = []
    for field in fields:
        value = getattr(profile, field, None)
        if not _is_filled(value):
            continue
        rendered = ", ".join(value) if field in PROFILE_LIST_FIELDS else str(value)
        lines.append(f"{PROFILE_FIELD_LABELS[field]}: {rendered}")
    return "\n".join(lines)


def render_profile_sections(
    profile: Any, excluded_fields: list[str] | tuple[str, ...] = ()
) -> list[tuple[str, str, str]]:
    """`(chave, título, texto)` das seções com algum campo preenchido e permitido."""
    sections = []
    for key, label, fields in PROFILE_SECTIONS:
        allowed = tuple(field for field in fields if field not in excluded_fields)
        text = render_profile_text(profile, allowed)
        if text:
            sections.append((key, f"{PROFILE_SECTION_TITLE_PREFIX}{label}", text))
    return sections


def profile_section_key(title: str) -> str | None:
    for key, label, _fields in PROFILE_SECTIONS:
        if title == f"{PROFILE_SECTION_TITLE_PREFIX}{label}":
            return key
    return None


def profile_source_id(company_id: uuid.UUID, section_key: str) -> uuid.UUID:
    """Id estável da fonte, igual na busca semântica e na lexical."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"guildbox:company_profile:{company_id}:{section_key}")


def strip_excluded_fields(text: str, excluded_fields: list[str] | tuple[str, ...]) -> str:
    """Remove de um texto renderizado as linhas `Rótulo: valor` dos campos excluídos."""
    prefixes = tuple(
        f"{PROFILE_FIELD_LABELS[field]}:"
        for field in excluded_fields
        if field in PROFILE_FIELD_LABELS
    )
    if not prefixes:
        return text
    return "\n".join(line for line in text.splitlines() if not line.startswith(prefixes))


def _apply(
    db: Session, company: Company, values: dict[str, Any], *, merge: bool = False
) -> CompanyProfile:
    profile = get_or_create_profile(db, company)
    changed = False
    for field in PROFILE_FIELDS:
        new_value = _normalized(field, values.get(field))
        if merge and not _is_filled(new_value):
            continue
        if getattr(profile, field) != new_value:
            setattr(profile, field, new_value)
            changed = True
    if changed:
        profile.content_version += 1
        _reindex_primary_base(db, company)
        commit_or_flush(db)
        db.refresh(profile)
    return profile


def _reindex_primary_base(db: Session, company: Company) -> None:
    """O Perfil é indexado na Base principal: mudou, ela precisa reindexar."""
    from app.knowledge.models import KnowledgeBase, KnowledgeBaseStatus
    from app.knowledge.structured_indexing import bump_index_version

    primary = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.is_primary.is_(True),
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    )
    if primary is not None:
        bump_index_version(db, primary)


def _normalized(field: str, value: Any) -> Any:
    if field in PROFILE_LIST_FIELDS:
        return [item.strip() for item in value or [] if item and item.strip()]
    if value is None:
        return None
    stripped = str(value).strip()
    return stripped or None


def _is_filled(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value)
    return value is not None and str(value).strip() != ""
