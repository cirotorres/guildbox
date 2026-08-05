"""Persistência da sessão conversacional do Scheduling Agent V2."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.core.config import get_settings
from app.scheduling.agent_v2.types import SchedulingAgentMemory, SchedulingAgentSessionState
from app.scheduling.models import SchedulingAgentSession, SchedulingAgentSessionStatus

ACTIVE_STATUSES = {
    SchedulingAgentSessionStatus.COLLECTING.value,
    SchedulingAgentSessionStatus.OFFERING_SLOTS.value,
    SchedulingAgentSessionStatus.AWAITING_CONFIRMATION.value,
}


def get_active(
    db: Session,
    company: Company,
    conversation: Conversation,
) -> SchedulingAgentSession | None:
    """Retorna a sessão V2 ativa da conversa, se existir."""
    return db.scalar(
        select(SchedulingAgentSession).where(
            SchedulingAgentSession.company_id == company.id,
            SchedulingAgentSession.conversation_id == conversation.id,
            SchedulingAgentSession.status.in_(ACTIVE_STATUSES),
        )
    )


def open_for_conversation(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    owner_agent: Agent,
    inbound_message: Message,
    memory: SchedulingAgentMemory | None = None,
) -> SchedulingAgentSession:
    """Abre ou reutiliza uma sessão V2 ativa para a conversa."""
    existing = get_active(db, company, conversation)
    if existing is not None:
        return existing
    session = SchedulingAgentSession(
        company_id=company.id,
        conversation_id=conversation.id,
        customer_id=customer.id,
        owner_agent_id=owner_agent.id,
        status=SchedulingAgentSessionStatus.COLLECTING,
        memory=_memory_to_payload(memory or SchedulingAgentMemory()),
        last_message_id=inbound_message.id,
        turn_count=0,
        expires_at=_default_expiration(),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def update_after_turn(
    db: Session,
    session: SchedulingAgentSession,
    *,
    state: SchedulingAgentSessionState,
    memory: SchedulingAgentMemory | None = None,
    last_message_id: uuid.UUID | None = None,
    completed_appointment_id: uuid.UUID | None = None,
) -> SchedulingAgentSession:
    """Atualiza a sessão após uma resposta do especialista."""
    session.status = SchedulingAgentSessionStatus(state.value)
    if memory is not None:
        session.memory = _memory_to_payload(memory)
    if last_message_id is not None:
        session.last_message_id = last_message_id
    if completed_appointment_id is not None:
        session.completed_appointment_id = completed_appointment_id
    session.turn_count += 1
    session.expires_at = _default_expiration()
    db.commit()
    db.refresh(session)
    return session


def close(
    db: Session,
    session: SchedulingAgentSession,
    *,
    state: SchedulingAgentSessionState,
    completed_appointment_id: uuid.UUID | None = None,
) -> SchedulingAgentSession:
    """Fecha uma sessão V2 e libera o controle para o agente principal."""
    if state not in {
        SchedulingAgentSessionState.COMPLETED,
        SchedulingAgentSessionState.CANCELLED,
        SchedulingAgentSessionState.ABANDONED,
        SchedulingAgentSessionState.NEEDS_HUMAN,
    }:
        raise ValueError("close exige um estado terminal da sessão V2.")
    return update_after_turn(
        db,
        session,
        state=state,
        completed_appointment_id=completed_appointment_id,
    )


def _default_expiration() -> datetime:
    settings = get_settings()
    return datetime.now(UTC) + timedelta(
        minutes=settings.scheduling_agent_v2_session_ttl_minutes
    )


def _memory_to_payload(memory: SchedulingAgentMemory) -> dict:
    return {
        "service_id": memory.service_id,
        "service_name": memory.service_name,
        "target_date": memory.target_date.isoformat() if memory.target_date else None,
        "preferred_period": memory.preferred_period,
        "preferred_time": memory.preferred_time,
        "professional_name": memory.professional_name,
        "customer_name": memory.customer_name,
        "notes": memory.notes,
        "offered_slots": memory.offered_slots,
        "selected_slot": memory.selected_slot,
        "offered_appointments": memory.offered_appointments,
        "selected_appointment": memory.selected_appointment,
        "appointment_id": memory.appointment_id,
        "updated_at": (
            memory.updated_at.isoformat()
            if memory.updated_at is not None
            else datetime.now(UTC).isoformat()
        ),
    }


def memory_from_payload(payload: object) -> SchedulingAgentMemory:
    """Reconstrói a memória V2 a partir do JSONB persistido."""
    if not isinstance(payload, dict):
        return SchedulingAgentMemory()

    return SchedulingAgentMemory(
        service_id=_optional_string(payload.get("service_id")),
        service_name=_optional_string(payload.get("service_name")),
        target_date=_optional_date(payload.get("target_date")),
        preferred_period=_optional_string(payload.get("preferred_period")),
        preferred_time=_optional_string(payload.get("preferred_time")),
        professional_name=_optional_string(payload.get("professional_name")),
        customer_name=_optional_string(payload.get("customer_name")),
        notes=_optional_string(payload.get("notes")),
        offered_slots=_dict_list(payload.get("offered_slots")),
        selected_slot=_optional_dict(payload.get("selected_slot")),
        offered_appointments=_dict_list(payload.get("offered_appointments")),
        selected_appointment=_optional_dict(payload.get("selected_appointment")),
        appointment_id=_optional_string(payload.get("appointment_id")),
        updated_at=_optional_datetime(payload.get("updated_at")),
    )


def _optional_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _optional_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _optional_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return None


def _optional_dict(value: object) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _dict_list(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
