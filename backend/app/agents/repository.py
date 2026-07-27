"""Persistência de Agent com isolamento explícito por Company."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agents.models import (
    Agent,
    AgentChangeRequest,
    AgentChangeRequestStatus,
    AgentStatus,
)


def list_by_company(
    db: Session, company_id: uuid.UUID, channel_id: uuid.UUID | None = None
) -> list[Agent]:
    stmt = select(Agent).where(Agent.company_id == company_id)
    if channel_id is not None:
        stmt = stmt.where(Agent.channel_id == channel_id)
    return list(db.scalars(stmt.order_by(Agent.created_at)))


def get_for_company(
    db: Session,
    company_id: uuid.UUID,
    agent_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Agent | None:
    stmt = select(Agent).where(Agent.id == agent_id, Agent.company_id == company_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_active_for_channel(
    db: Session, company_id: uuid.UUID, channel_id: uuid.UUID
) -> Agent | None:
    return db.scalar(
        select(Agent).where(
            Agent.company_id == company_id,
            Agent.channel_id == channel_id,
            Agent.status == AgentStatus.ACTIVE,
        )
    )


def count_for_channel(
    db: Session, company_id: uuid.UUID, channel_id: uuid.UUID
) -> int:
    stmt = select(func.count()).where(
        Agent.company_id == company_id, Agent.channel_id == channel_id
    )
    return db.scalar(stmt) or 0


def save(db: Session, agent: Agent) -> Agent:
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def activate(db: Session, agent: Agent) -> Agent:
    """Pausa o Agent anterior e ativa o escolhido na mesma transação."""
    db.execute(
        update(Agent)
        .where(
            Agent.company_id == agent.company_id,
            Agent.channel_id == agent.channel_id,
            Agent.status == AgentStatus.ACTIVE,
            Agent.id != agent.id,
        )
        .values(status=AgentStatus.PAUSED)
    )
    agent.status = AgentStatus.ACTIVE
    return save(db, agent)


def delete(db: Session, agent: Agent) -> None:
    db.delete(agent)
    db.commit()


def list_change_requests(
    db: Session,
    company_id: uuid.UUID,
    *,
    status: AgentChangeRequestStatus | None = None,
    agent_id: uuid.UUID | None = None,
    requested_by_user_id: uuid.UUID | None = None,
) -> list[AgentChangeRequest]:
    stmt = select(AgentChangeRequest).where(AgentChangeRequest.company_id == company_id)
    if status is not None:
        stmt = stmt.where(AgentChangeRequest.status == status)
    if agent_id is not None:
        stmt = stmt.where(AgentChangeRequest.agent_id == agent_id)
    if requested_by_user_id is not None:
        stmt = stmt.where(AgentChangeRequest.requested_by_user_id == requested_by_user_id)
    return list(db.scalars(stmt.order_by(AgentChangeRequest.created_at.desc())))


def get_change_request_for_company(
    db: Session,
    company_id: uuid.UUID,
    request_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> AgentChangeRequest | None:
    stmt = select(AgentChangeRequest).where(
        AgentChangeRequest.id == request_id,
        AgentChangeRequest.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def save_change_request(
    db: Session, change_request: AgentChangeRequest
) -> AgentChangeRequest:
    db.add(change_request)
    db.commit()
    db.refresh(change_request)
    return change_request
