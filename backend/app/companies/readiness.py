"""Prontidão da operação: o checklist do Owner novo (spec 0007 §1).

Calculado no backend para ser a mesma fonte da Home, do Agent e de futuras
notificações. Orienta, não bloqueia (regra do MVP).
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.models import Agent, AgentStatus
from app.ai.models import AIUsageOrigin, AIUsageRecord
from app.channels.models import Channel, ChannelConnectionStatus
from app.companies.models import Company, CompanyProfile
from app.companies.profile import (
    PROFILE_FIELD_LABELS,
    missing_completion_fields,
    profile_completion,
)
from app.knowledge.models import (
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    StructuredKnowledgeIndexStatus,
    agent_knowledge_bases,
)

DONE = "done"
PENDING = "pending"
ATTENTION = "attention"

# Ordem da tabela da SPEC: define também o `next_step_code`.
STEP_WEIGHTS: dict[str, int] = {
    "channel_connected": 15,
    "company_profile": 25,
    "offers": 15,
    "agent_created": 15,
    "playground_tested": 10,
    "agent_active": 15,
    "knowledge_indexed": 5,
}
PROFILE_DONE_THRESHOLD = 70
LEVELS: tuple[tuple[int, str], ...] = (
    (90, "ready"),
    (70, "assisted"),
    (40, "testable"),
    (0, "incomplete"),
)
_INDEXING_STATUSES = {
    StructuredKnowledgeIndexStatus.PENDING,
    StructuredKnowledgeIndexStatus.QUEUED,
    StructuredKnowledgeIndexStatus.INDEXING,
}


@dataclass(frozen=True)
class ReadinessStep:
    code: str
    status: str
    title: str
    detail: str
    href: str | None


@dataclass(frozen=True)
class Readiness:
    score: int
    level: str
    steps: list[ReadinessStep]
    next_step_code: str | None


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} e {items[-1]}"


def _channel_step(db: Session, company: Company) -> ReadinessStep:
    connected = db.scalars(
        select(Channel)
        .where(
            Channel.company_id == company.id,
            Channel.connection_status == ChannelConnectionStatus.CONNECTED,
        )
        .order_by(Channel.is_active.desc(), Channel.created_at)
    ).all()
    title, href = "Conectar um canal", "/app/canais"
    active = next((channel for channel in connected if channel.is_active), None)
    if active is not None:
        account = f"@{active.external_username}" if active.external_username else active.name
        return ReadinessStep(
            "channel_connected", DONE, title, f"Instagram {account} conectado", href
        )
    if connected:
        return ReadinessStep(
            "channel_connected",
            ATTENTION,
            title,
            "Canal conectado, mas desativado para atendimento",
            href,
        )
    return ReadinessStep("channel_connected", PENDING, title, "Nenhum canal conectado", href)


def _profile_step(profile: CompanyProfile | None) -> ReadinessStep:
    title, href = "Contar sobre a empresa", "/app/conhecimento/onboarding"
    completion = profile_completion(profile) if profile is not None else 0
    if completion >= PROFILE_DONE_THRESHOLD:
        return ReadinessStep(
            "company_profile", DONE, title, f"Perfil {completion}% preenchido", href
        )
    if completion == 0:
        return ReadinessStep("company_profile", PENDING, title, "Perfil ainda vazio", href)
    missing = [PROFILE_FIELD_LABELS[field].lower() for field in missing_completion_fields(profile)]
    return ReadinessStep(
        "company_profile",
        ATTENTION,
        title,
        f"Perfil {completion}% preenchido: faltam {_join(missing)}",
        href,
    )


def _offers_step(
    db: Session, company: Company, profile: CompanyProfile | None, primary_id
) -> ReadinessStep:
    counts = dict(
        db.execute(
            select(Knowledge.kind, func.count())
            .join(KnowledgeBase, KnowledgeBase.id == Knowledge.knowledge_base_id)
            .where(
                Knowledge.company_id == company.id,
                Knowledge.status == KnowledgeStatus.ACTIVE,
                Knowledge.kind.in_([KnowledgeKind.SERVICE, KnowledgeKind.PRODUCT]),
                KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
            )
            .group_by(Knowledge.kind)
        ).all()
    )
    services = counts.get(KnowledgeKind.SERVICE, 0)
    products = counts.get(KnowledgeKind.PRODUCT, 0)
    title = "Cadastrar o que você oferece"
    href = f"/app/conhecimento/{primary_id}" if primary_id else "/app/conhecimento"
    detail = (
        f"{_plural(services, 'serviço', 'serviços')}, "
        f"{_plural(products, 'produto', 'produtos')}"
    )
    if services or products:
        return ReadinessStep("offers", DONE, title, detail, href)
    if profile is not None and profile.main_offers:
        offers = _join(list(profile.main_offers)[:3])
        return ReadinessStep("offers", DONE, title, f"Ofertas no Perfil: {offers}", href)
    return ReadinessStep("offers", PENDING, title, "Nenhum serviço ou produto cadastrado", href)


def _agents(db: Session, company: Company) -> list[tuple[Agent, int]]:
    """Agents da Company com a quantidade de Bases ativas associadas."""
    linked = (
        select(func.count())
        .select_from(agent_knowledge_bases)
        .join(KnowledgeBase, KnowledgeBase.id == agent_knowledge_bases.c.knowledge_base_id)
        .where(
            agent_knowledge_bases.c.agent_id == Agent.id,
            agent_knowledge_bases.c.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
        .correlate(Agent)
        .scalar_subquery()
    )
    return [
        (agent, count)
        for agent, count in db.execute(
            select(Agent, linked).where(Agent.company_id == company.id).order_by(Agent.created_at)
        ).all()
    ]


def _agent_created_step(agents: list[tuple[Agent, int]]) -> ReadinessStep:
    title = "Criar o Funcionário"
    with_base = [agent for agent, count in agents if count]
    if with_base:
        return ReadinessStep(
            "agent_created",
            DONE,
            title,
            f"{_plural(len(with_base), 'Funcionário', 'Funcionários')} com Base associada",
            f"/app/funcionarios/{with_base[0].id}",
        )
    if agents:
        return ReadinessStep(
            "agent_created",
            ATTENTION,
            title,
            "Funcionário sem Base de Conhecimento associada",
            f"/app/funcionarios/{agents[0][0].id}",
        )
    return ReadinessStep(
        "agent_created", PENDING, title, "Nenhum Funcionário com Base associada",
        "/app/funcionarios/novo",
    )


def _playground_step(db: Session, company: Company, agent: Agent | None) -> ReadinessStep:
    tested = db.scalar(
        select(func.count())
        .select_from(AIUsageRecord)
        .where(
            AIUsageRecord.company_id == company.id,
            AIUsageRecord.origin == AIUsageOrigin.PLAYGROUND,
        )
    )
    href = f"/app/funcionarios/{agent.id}/playground" if agent else "/app/funcionarios"
    title = "Testar no Playground"
    if tested:
        return ReadinessStep(
            "playground_tested", DONE, title, _plural(tested, "teste feito", "testes feitos"), href
        )
    return ReadinessStep("playground_tested", PENDING, title, "Nenhum teste ainda", href)


def _agent_active_step(db: Session, company: Company, agent: Agent | None) -> ReadinessStep:
    rows = db.execute(
        select(Agent, Channel.connection_status)
        .join(Channel, Channel.id == Agent.channel_id)
        .where(Agent.company_id == company.id, Agent.status == AgentStatus.ACTIVE)
        .order_by(Agent.created_at)
    ).all()
    title = "Ativar"
    connected = [
        active for active, status in rows if status == ChannelConnectionStatus.CONNECTED
    ]
    if connected:
        return ReadinessStep(
            "agent_active", DONE, title, f"{connected[0].name} atendendo",
            f"/app/funcionarios/{connected[0].id}",
        )
    if rows:
        return ReadinessStep(
            "agent_active",
            ATTENTION,
            title,
            "Funcionário ativo em canal não conectado",
            f"/app/funcionarios/{rows[0][0].id}",
        )
    href = f"/app/funcionarios/{agent.id}" if agent else "/app/funcionarios"
    return ReadinessStep("agent_active", PENDING, title, "Nenhum Funcionário ativo", href)


def _knowledge_step(db: Session, company: Company) -> ReadinessStep:
    bases = db.scalars(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    ).all()
    title = "Conhecimento atualizado"
    if not bases:
        return ReadinessStep("knowledge_indexed", PENDING, title, "Nenhuma Base ativa", None)
    failed = [base for base in bases if base.structured_index_status == "failed"]
    if failed:
        error = failed[0].structured_index_error or "erro desconhecido"
        return ReadinessStep(
            "knowledge_indexed",
            PENDING,
            title,
            f"Falha ao atualizar {failed[0].name}: {error}",
            f"/app/conhecimento/{failed[0].id}",
        )
    stale = [
        base
        for base in bases
        if base.structured_index_status in _INDEXING_STATUSES
        or base.structured_index_version != base.content_version
    ]
    if stale:
        return ReadinessStep(
            "knowledge_indexed", ATTENTION, title, f"{stale[0].name} atualizando…", None
        )
    return ReadinessStep("knowledge_indexed", DONE, title, "Conhecimento em dia", None)


def compute_readiness(db: Session, company: Company) -> Readiness:
    # A Home lê a prontidão: também recupera reindexação órfã da Company (E4).
    from app.knowledge.structured_indexing import reconcile_structured_indexes

    reconcile_structured_indexes(db, company_id=company.id)
    profile = db.get(CompanyProfile, company.id)
    primary_id = db.scalar(
        select(KnowledgeBase.id).where(
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.is_primary.is_(True),
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    )
    agents = _agents(db, company)
    first_agent = agents[0][0] if agents else None
    steps = [
        _channel_step(db, company),
        _profile_step(profile),
        _offers_step(db, company, profile, primary_id),
        _agent_created_step(agents),
        _playground_step(db, company, first_agent),
        _agent_active_step(db, company, first_agent),
        _knowledge_step(db, company),
    ]
    score = sum(STEP_WEIGHTS[step.code] for step in steps if step.status == DONE)
    level = next(name for minimum, name in LEVELS if score >= minimum)
    next_step = next((step.code for step in steps if step.status != DONE), None)
    return Readiness(score=score, level=level, steps=steps, next_step_code=next_step)
