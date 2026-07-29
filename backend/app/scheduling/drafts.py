"""Sessão de rascunho conversacional do Scheduling Core."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.scheduling import repository
from app.scheduling.models import AppointmentDraft, AppointmentDraftStatus


def get_active(
    db: Session,
    company: Company,
    conversation: Conversation,
) -> AppointmentDraft | None:
    """Retorna o rascunho ativo da conversa, se houver."""
    return repository.get_active_draft_for_conversation(db, company.id, conversation.id)


def open_for_conversation(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
) -> AppointmentDraft:
    """Cria um rascunho de agendamento para a conversa atual."""
    draft = AppointmentDraft(
        company_id=company.id,
        conversation_id=conversation.id,
        customer_id=customer.id,
        agent_id=agent.id,
        status=AppointmentDraftStatus.COLLECTING,
        collected_data={},
        last_message_id=inbound_message.id,
        expires_at=datetime.now(UTC) + timedelta(hours=2),
    )
    db.add(draft)
    db.flush()
    return draft


def save(
    db: Session,
    draft: AppointmentDraft,
    *,
    inbound_message: Message,
    status: AppointmentDraftStatus | None = None,
    data: dict | None = None,
) -> None:
    """Atualiza estado comum do rascunho e confirma a transação atual."""
    if status is not None:
        draft.status = status
    if data is not None:
        draft.collected_data = data
    draft.last_message_id = inbound_message.id
    db.commit()


def mark_completed(
    db: Session,
    draft: AppointmentDraft,
    *,
    inbound_message: Message,
    appointment_id: UUID,
    data: dict,
) -> None:
    """Marca o rascunho como concluído após criação real do Appointment."""
    draft.status = AppointmentDraftStatus.COMPLETED
    draft.completed_appointment_id = appointment_id
    draft.collected_data = data
    draft.last_message_id = inbound_message.id
    db.commit()
