"""Regras do domínio de Funcionários Virtuais."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import repository
from app.agents.models import (
    Agent,
    AgentChangeRequest,
    AgentChangeRequestStatus,
    AgentStatus,
    OutsideHoursBehavior,
)
from app.agents.schemas import (
    AgentChangeRequestReview,
    AgentCreate,
    AgentProposedChanges,
    AgentUpdate,
)
from app.billing.plans import limits_for
from app.channels import repository as channel_repository
from app.channels.models import Channel
from app.companies.models import Company, User, UserRole
from app.core.config import get_settings
from app.core.exceptions import (
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    PlanLimitError,
)
from app.knowledge import repository as knowledge_repository
from app.knowledge import service as knowledge_service
from app.knowledge.models import KnowledgeOnboardingRun, KnowledgeOnboardingRunStatus


class AgentActivationConflictError(DomainError):
    """Duas ativações concorrentes disputaram o mesmo Channel."""

    status_code = 409


class AgentChangeRequestConflictError(DomainError):
    status_code = 409


def _get_owned_channel(db: Session, company: Company, channel_id: uuid.UUID) -> Channel:
    channel = channel_repository.get_for_company(db, company.id, channel_id)
    if channel is None:
        raise NotFoundError("Canal não encontrado.")
    return channel


def _get_owned(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Agent:
    agent = repository.get_for_company(db, company.id, agent_id, for_update=for_update)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    return agent


def _serialized(
    data: AgentCreate | AgentUpdate | AgentProposedChanges,
    *,
    exclude_unset: bool = False,
) -> dict:
    """Converte enums, horários e chaves do schedule em JSON persistível."""
    return data.model_dump(mode="json", exclude_unset=exclude_unset)


def _validate_outside_hours(behavior: OutsideHoursBehavior, message: str | None) -> None:
    if behavior is OutsideHoursBehavior.AUTOMATIC_REPLY and not message:
        raise DomainError("A resposta automática fora do horário exige uma mensagem.")


def _validated_config_changes(agent: Agent, changes: dict) -> None:
    behavior = OutsideHoursBehavior(
        changes.get("outside_hours_behavior", agent.outside_hours_behavior)
    )
    message = changes.get("outside_hours_message", agent.outside_hours_message)
    _validate_outside_hours(behavior, message)


def _apply_config_changes(agent: Agent, changes: dict) -> None:
    _validated_config_changes(agent, changes)
    for field, value in changes.items():
        setattr(agent, field, value)
    agent.config_version += 1


def _validate_proposed_changes(db: Session, company: Company, agent: Agent, changes: dict) -> None:
    config_changes = {
        field: value for field, value in changes.items() if field != "knowledge_base_ids"
    }
    _validated_config_changes(agent, config_changes)
    if "knowledge_base_ids" in changes:
        knowledge_service.validate_active_bases(
            db, company, [uuid.UUID(item) for item in changes["knowledge_base_ids"]]
        )


def _validate_channel_change(
    db: Session,
    company: Company,
    agent: Agent,
    channel_id: uuid.UUID,
) -> None:
    _get_owned_channel(db, company, channel_id)
    if channel_id == agent.channel_id:
        return
    if agent.status == AgentStatus.ACTIVE:
        active = repository.get_active_for_channel(db, company.id, channel_id)
        if active is not None and active.id != agent.id:
            raise AgentActivationConflictError(
                "Pause o Funcionário Virtual ativo no canal de destino antes de mover este."
            )


def _apply_proposed_changes(db: Session, company: Company, agent: Agent, changes: dict) -> None:
    published_changes = dict(changes)
    knowledge_base_ids = published_changes.pop("knowledge_base_ids", None)
    _validated_config_changes(agent, published_changes)
    for field, value in published_changes.items():
        setattr(agent, field, value)

    if knowledge_base_ids is not None:
        parsed_ids = [uuid.UUID(item) for item in knowledge_base_ids]
        try:
            knowledge_service.validate_active_bases(db, company, parsed_ids, for_update=True)
        except NotFoundError as exc:
            raise AgentChangeRequestConflictError(
                "Uma ou mais Bases de Conhecimento da proposta não estão mais disponíveis."
            ) from exc
        knowledge_repository.replace_for_agent(db, company.id, agent.id, parsed_ids)
    agent.config_version += 1


def _onboarding_run_to_apply(
    db: Session, company: Company, run_id: uuid.UUID | str | None
) -> KnowledgeOnboardingRun | None:
    """Valida o run antes de qualquer gravação: outro tenant é 404."""
    if run_id is None:
        return None
    run = db.scalar(
        select(KnowledgeOnboardingRun).where(
            KnowledgeOnboardingRun.id == uuid.UUID(str(run_id)),
            KnowledgeOnboardingRun.company_id == company.id,
        )
    )
    if run is None:
        raise NotFoundError("Execução de onboarding não encontrada.")
    if run.status != KnowledgeOnboardingRunStatus.PUBLISHED:
        raise AgentChangeRequestConflictError(
            "Só é possível aplicar o comportamento de um onboarding publicado."
        )
    return run


def _mark_behavior_applied(db: Session, run: KnowledgeOnboardingRun | None) -> None:
    if run is None or run.agent_behavior_applied_at is not None:
        return
    run.agent_behavior_applied_at = datetime.now(UTC)
    db.add(run)
    db.commit()


def create_agent(db: Session, company: Company, data: AgentCreate) -> Agent:
    _get_owned_channel(db, company, data.channel_id)
    run = _onboarding_run_to_apply(db, company, data.apply_onboarding_run_id)
    if data.knowledge_base_ids:
        knowledge_service.validate_active_bases(db, company, data.knowledge_base_ids)

    if get_settings().plan_limits_enabled:
        limit = limits_for(company.plan).max_agents_per_channel
        current = repository.count_for_channel(db, company.id, data.channel_id)
        if current >= limit:
            raise PlanLimitError(
                f"Seu plano permite até {limit} Funcionário(s) Virtual(is) por canal."
            )

    values = _serialized(data)
    for field in ("channel_id", "knowledge_base_ids", "apply_onboarding_run_id"):
        values.pop(field)
    agent = Agent(
        company_id=company.id,
        channel_id=data.channel_id,
        status=AgentStatus.PAUSED,
        **values,
    )
    agent = repository.save(db, agent)
    # Sem lista explícita, o Agent já nasce com a Base principal (spec 0004).
    base_ids = data.knowledge_base_ids
    if base_ids is None:
        base_ids = [knowledge_service.ensure_primary_base(db, company).id]
    if base_ids:
        knowledge_repository.replace_for_agent(db, company.id, agent.id, base_ids)
        db.commit()
        db.refresh(agent)
    _mark_behavior_applied(db, run)
    return agent


def list_agents(db: Session, company: Company, channel_id: uuid.UUID | None = None) -> list[Agent]:
    if channel_id is not None:
        _get_owned_channel(db, company, channel_id)
    return repository.list_by_company(db, company.id, channel_id)


def get_agent(db: Session, company: Company, agent_id: uuid.UUID) -> Agent:
    return _get_owned(db, company, agent_id)


def update_agent(db: Session, company: Company, agent_id: uuid.UUID, data: AgentUpdate) -> Agent:
    agent = _get_owned(db, company, agent_id, for_update=True)
    changes = _serialized(data, exclude_unset=True)
    run = _onboarding_run_to_apply(db, company, changes.pop("apply_onboarding_run_id", None))
    if not changes and run is None:
        raise DomainError("Informe ao menos uma alteração.")
    if "channel_id" in changes:
        changes["channel_id"] = uuid.UUID(changes["channel_id"])
        _validate_channel_change(db, company, agent, changes["channel_id"])
    if changes:
        _apply_config_changes(agent, changes)
        agent = repository.save(db, agent)
    _mark_behavior_applied(db, run)
    return agent


def activate_agent(db: Session, company: Company, agent_id: uuid.UUID) -> Agent:
    agent = _get_owned(db, company, agent_id)
    try:
        return repository.activate(db, agent)
    except IntegrityError as exc:
        db.rollback()
        raise AgentActivationConflictError(
            "Não foi possível ativar o Funcionário Virtual devido a uma alteração concorrente."
        ) from exc


def pause_agent(db: Session, company: Company, agent_id: uuid.UUID) -> Agent:
    agent = _get_owned(db, company, agent_id)
    agent.status = AgentStatus.PAUSED
    return repository.save(db, agent)


def delete_agent(db: Session, company: Company, agent_id: uuid.UUID) -> None:
    repository.delete(db, _get_owned(db, company, agent_id))


def _get_change_request_owned(
    db: Session,
    company: Company,
    request_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> AgentChangeRequest:
    change_request = repository.get_change_request_for_company(
        db, company.id, request_id, for_update=for_update
    )
    if change_request is None:
        raise NotFoundError("Solicitação de alteração não encontrada.")
    return change_request


def create_change_request(
    db: Session,
    company: Company,
    operator: User,
    agent_id: uuid.UUID,
    changes_data: AgentProposedChanges,
) -> AgentChangeRequest:
    if operator.role != UserRole.OPERATOR:
        raise PermissionDeniedError("Apenas operadores podem solicitar alterações.")
    agent = _get_owned(db, company, agent_id)
    changes = _serialized(changes_data, exclude_unset=True)
    if not changes:
        raise DomainError("Informe ao menos uma alteração.")
    _validate_proposed_changes(db, company, agent, changes)

    change_request = AgentChangeRequest(
        company_id=company.id,
        agent_id=agent.id,
        requested_by_user_id=operator.id,
        requested_by_name=operator.name,
        proposed_changes=changes,
        base_config_version=agent.config_version,
        status=AgentChangeRequestStatus.PENDING,
    )
    try:
        return repository.save_change_request(db, change_request)
    except IntegrityError as exc:
        db.rollback()
        raise AgentChangeRequestConflictError(
            "Já existe uma solicitação de alteração pendente para este Funcionário Virtual."
        ) from exc


def list_change_requests(
    db: Session,
    company: Company,
    user: User,
    *,
    status: AgentChangeRequestStatus | None = None,
    agent_id: uuid.UUID | None = None,
) -> list[AgentChangeRequest]:
    if agent_id is not None:
        _get_owned(db, company, agent_id)
    requester = user.id if user.role == UserRole.OPERATOR else None
    return repository.list_change_requests(
        db,
        company.id,
        status=status,
        agent_id=agent_id,
        requested_by_user_id=requester,
    )


def get_change_request(
    db: Session, company: Company, user: User, request_id: uuid.UUID
) -> AgentChangeRequest:
    change_request = _get_change_request_owned(db, company, request_id)
    if user.role == UserRole.OPERATOR and change_request.requested_by_user_id != user.id:
        raise NotFoundError("Solicitação de alteração não encontrada.")
    return change_request


def _prepare_review(
    db: Session,
    company: Company,
    owner: User,
    request_id: uuid.UUID,
) -> tuple[AgentChangeRequest, Agent]:
    if owner.role != UserRole.OWNER:
        raise PermissionDeniedError("Apenas o proprietário pode revisar alterações.")
    change_request = _get_change_request_owned(db, company, request_id, for_update=True)
    if change_request.status != AgentChangeRequestStatus.PENDING:
        raise AgentChangeRequestConflictError("Esta solicitação já foi revisada.")
    agent = _get_owned(db, company, change_request.agent_id, for_update=True)
    return change_request, agent


def approve_change_request(
    db: Session,
    company: Company,
    owner: User,
    request_id: uuid.UUID,
    review: AgentChangeRequestReview,
) -> AgentChangeRequest:
    change_request, agent = _prepare_review(db, company, owner, request_id)
    if agent.config_version != change_request.base_config_version:
        raise AgentChangeRequestConflictError(
            "A configuração do Funcionário Virtual mudou após esta solicitação. "
            "Rejeite-a e peça uma nova proposta."
        )

    _apply_proposed_changes(db, company, agent, change_request.proposed_changes)
    change_request.status = AgentChangeRequestStatus.APPROVED
    change_request.reviewed_by_user_id = owner.id
    change_request.reviewed_by_name = owner.name
    change_request.review_note = review.note
    change_request.reviewed_at = datetime.now(UTC)
    db.add(agent)
    db.add(change_request)
    db.commit()
    db.refresh(change_request)
    return change_request


def reject_change_request(
    db: Session,
    company: Company,
    owner: User,
    request_id: uuid.UUID,
    review: AgentChangeRequestReview,
) -> AgentChangeRequest:
    if not review.note:
        raise DomainError("Informe o motivo da rejeição.")
    change_request, _agent = _prepare_review(db, company, owner, request_id)
    change_request.status = AgentChangeRequestStatus.REJECTED
    change_request.reviewed_by_user_id = owner.id
    change_request.reviewed_by_name = owner.name
    change_request.review_note = review.note
    change_request.reviewed_at = datetime.now(UTC)
    return repository.save_change_request(db, change_request)
