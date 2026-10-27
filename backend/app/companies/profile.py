"""Perfil da Empresa: fatos institucionais compartilhados por todos os Agents.

O Perfil pertence à Company (D3 da spec 0001). Ajustes de um Agent específico
ficam no Agent (`profile_extra_context`, `profile_excluded_fields`) e nunca
alteram o Perfil.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.companies.models import Company, CompanyProfile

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
    db.commit()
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
        db.commit()
        db.refresh(profile)
    return profile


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
