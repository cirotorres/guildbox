"""Confirmação transacional de agendamento conversacional."""

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.scheduling import drafts as draft_session
from app.scheduling import responses
from app.scheduling.models import AppointmentDraft, AppointmentDraftStatus
from app.scheduling.schemas import AppointmentCreateCommand
from app.scheduling.service import AppointmentConflictError, create_confirmed_appointment
from app.scheduling.types import SchedulingConversationResult


def confirm_from_draft(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    draft: AppointmentDraft,
    data: dict,
) -> SchedulingConversationResult:
    """Cria o Appointment real a partir de um rascunho já validado."""
    selected = data.get("selected_slot") or {}
    try:
        appointment = create_confirmed_appointment(
            db,
            company,
            AppointmentCreateCommand(
                service_id=uuid.UUID(data["service_id"]),
                professional_id=uuid.UUID(selected["professional_id"]),
                starts_at=datetime.fromisoformat(selected["starts_at"]),
                timezone=selected["timezone"],
                customer_name=customer.display_name or "Cliente",
                customer_contact=_customer_contact(customer),
                customer_id=customer.id,
                conversation_id=conversation.id,
                created_by_agent_id=agent.id,
                confirmation_message_id=inbound_message.id,
                source="agent",
                notes="Agendamento criado pela conversa GuildBox.",
                idempotency_key=uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"guildbox:appointment:{draft.id}:{inbound_message.id}",
                ),
            ),
        )
    except AppointmentConflictError:
        data.pop("selected_slot", None)
        data.pop("offered_slots", None)
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.AWAITING_SLOT,
            data=data,
        )
        return SchedulingConversationResult(responses.conflict())

    draft_session.mark_completed(
        db,
        draft,
        inbound_message=inbound_message,
        appointment_id=appointment.id,
        data=data,
    )
    return SchedulingConversationResult(
        responses.confirmed(
            data,
            appointment.professional_name_snapshot,
            appointment.starts_at,
            appointment.timezone,
        )
    )


def _customer_contact(customer: Customer) -> str | None:
    if customer.external_username:
        username = customer.external_username.strip()
        return username if username.startswith("@") else f"@{username}"
    return customer.external_customer_id
