"""Sugestões determinísticas para criar um Funcionário a partir do Perfil.

Templates fixos em pt-BR, sem LLM: previsíveis, baratos e testáveis (spec 0004
§4). Uma versão com modelo pode substituir o conteúdo sem mudar o contrato.
"""

from dataclasses import dataclass, field

from app.companies.models import Company, CompanyProfile


@dataclass(frozen=True)
class AgentSuggestions:
    available: bool
    objective: str | None = None
    personality: str | None = None
    disclosure: str | None = None
    name_examples: list[str] = field(default_factory=list)


def _join_offers(offers: list[str]) -> str:
    if not offers:
        return "os produtos e serviços"
    if len(offers) == 1:
        return offers[0]
    return f"{', '.join(offers[:-1])} e {offers[-1]}"


def build_suggestions(company: Company, profile: CompanyProfile | None) -> AgentSuggestions:
    has_content = profile is not None and any(
        (profile.public_name, profile.segment, profile.short_description, profile.main_offers)
    )
    if not has_content:
        return AgentSuggestions(available=False)
    name = profile.public_name or company.name
    offers = _join_offers(list(profile.main_offers or [])[:3])
    personality = "Cordial, objetiva e atenciosa"
    if profile.segment:
        personality += f", com a linguagem de quem entende de {profile.segment}"
    return AgentSuggestions(
        available=True,
        objective=(
            f"Recepcionar clientes da {name}, tirar dúvidas sobre {offers} e "
            "encaminhar para um atendente quando faltar informação."
        ),
        personality=f"{personality}.",
        disclosure=(
            f"Sou a assistente virtual da {name} e posso tirar dúvidas e ajudar no "
            "atendimento inicial."
        ),
        name_examples=[
            name[:240] + " Atendimento" if len(name) > 240 else f"Atendimento {name}",
            f"Assistente {name}"[:255],
            "Recepcionista Virtual",
        ],
    )
