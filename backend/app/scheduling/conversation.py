"""Fluxo conversacional determinístico para criação de agendamentos."""

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.agent_runtime.intents import AgentIntent
from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.core.exceptions import DomainError, NotFoundError
from app.scheduling import confirmation
from app.scheduling import drafts as draft_session
from app.scheduling import parser
from app.scheduling import policy
from app.scheduling import repository
from app.scheduling import resolver
from app.scheduling import responses
from app.scheduling import slots as slot_selector
from app.scheduling.models import AppointmentDraft, AppointmentDraftStatus
from app.scheduling.schemas import AvailableSlot
from app.scheduling.service import list_available_slots
from app.scheduling.types import SchedulingConversationResult


def try_handle_scheduling_message(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    intent: AgentIntent | None = None,
) -> SchedulingConversationResult | None:
    """Retorna uma resposta de agenda ou None para seguir para IA geral."""
    draft = draft_session.get_active(db, company, conversation)
    draft_existed = draft is not None
    normalized = parser.normalize(inbound_message.content)
    now = datetime.now(ZoneInfo(agent.timezone))
    extraction = parser.extract_appointment_data(
        inbound_message.content,
        normalized,
        now.date(),
    )
    normalized = extraction.normalized
    if draft is None and _is_appointment_status_question(normalized):
        return _appointment_status_answer(db, company, customer, normalized, agent)
    if (
        draft is None
        and intent != AgentIntent.APPOINTMENT_CREATE_REQUEST
        and not extraction.looks_like_operation
    ):
        return None

    services = repository.deduplicate_schedulable_services_by_name(
        db,
        company.id,
        repository.list_schedulable_services_for_agent(db, company.id, agent.id),
    )
    if not services:
        return SchedulingConversationResult(
            responses.no_schedulable_services(),
            needs_human=True,
            warnings=["appointment_no_services"],
        )

    if draft is None:
        draft = draft_session.open_for_conversation(
            db,
            company,
            customer=customer,
            conversation=conversation,
            inbound_message=inbound_message,
            agent=agent,
        )

    if extraction.is_cancel:
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.CANCELLED,
        )
        return SchedulingConversationResult(
            responses.cancelled_draft()
        )

    if extraction.is_light_touch:
        draft_session.save(db, draft, inbound_message=inbound_message)
        return SchedulingConversationResult(
            responses.active_draft_reminder(draft.collected_data or {})
        )

    data = dict(draft.collected_data or {})
    resolved = resolver.apply_extraction(
        data,
        normalized=normalized,
        extraction=extraction,
        services=services,
    )
    data = resolved.data

    continues_scheduling = any(
        (
            extraction.looks_like_operation,
            resolved.service_matched,
            resolved.service_mentioned,
            extraction.target_date is not None,
            extraction.preferred_time is not None,
            extraction.preferred_period is not None,
            resolved.professional_matched,
            resolved.option_selected,
            extraction.is_confirmation,
        )
    )
    if draft_existed and not continues_scheduling:
        draft_session.save(db, draft, inbound_message=inbound_message, data=data)
        return SchedulingConversationResult(responses.off_topic_draft(data))

    if draft.status == AppointmentDraftStatus.AWAITING_CONFIRMATION:
        if extraction.is_confirmation:
            return confirmation.confirm_from_draft(
                db,
                company,
                customer=customer,
                conversation=conversation,
                inbound_message=inbound_message,
                agent=agent,
                draft=draft,
                data=data,
            )
        if "selected_slot" in data and not extraction.is_confirmation:
            draft_session.save(db, draft, inbound_message=inbound_message, data=data)
            return SchedulingConversationResult(responses.confirmation(data))

    missing = _missing_fields(data)
    if missing:
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.COLLECTING,
            data=data,
        )
        return SchedulingConversationResult(
            responses.question_for_missing(missing, services, data)
        )

    if data.get("selected_slot"):
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.AWAITING_CONFIRMATION,
            data=data,
        )
        return SchedulingConversationResult(responses.confirmation(data))

    try:
        slots = _candidate_slots(db, company, data)
    except (DomainError, NotFoundError):
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.HANDOFF,
            data=data,
        )
        return SchedulingConversationResult(
            responses.invalid_reference(),
            needs_human=True,
            warnings=["appointment_invalid_reference"],
        )

    if not slots:
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.AWAITING_SLOT,
            data=data,
        )
        return SchedulingConversationResult(
            responses.no_slots_available()
        )

    selected = slot_selector.select_matching_slot(data, slots)
    if selected is not None:
        data["selected_slot"] = slot_selector.slot_to_data(selected)
        draft_session.save(
            db,
            draft,
            inbound_message=inbound_message,
            status=AppointmentDraftStatus.AWAITING_CONFIRMATION,
            data=data,
        )
        return SchedulingConversationResult(responses.confirmation(data))

    offered = [
        slot_selector.slot_to_data(slot)
        for slot in slot_selector.presentable_slots(slots, data)
    ]
    data["offered_slots"] = offered
    draft_session.save(
        db,
        draft,
        inbound_message=inbound_message,
        status=AppointmentDraftStatus.AWAITING_SLOT,
        data=data,
    )
    return SchedulingConversationResult(responses.slot_options(data, offered))


def looks_like_scheduling_request(message: str) -> bool:
    """Detecta pedido inicial de agenda sem criar rascunho."""
    return policy.looks_like_scheduling_request(message)


def _candidate_slots(db: Session, company: Company, data: dict) -> list[AvailableSlot]:
    service_id = uuid.UUID(data["service_id"])
    target = date.fromisoformat(data["target_date"])
    slots = list_available_slots(db, company, service_id, target, limit=100)
    return slot_selector.filter_slots(slots, data)


def _is_appointment_status_question(normalized: str) -> bool:
    return policy.is_appointment_status_question(normalized)


def _appointment_status_answer(
    db: Session,
    company: Company,
    customer: Customer,
    normalized: str,
    agent: Agent,
) -> SchedulingConversationResult:
    today = datetime.now(ZoneInfo(agent.timezone)).date()
    target_date = parser.extract_date(normalized, today)
    starts_from = datetime.combine(
        target_date or today,
        datetime.min.time(),
        ZoneInfo(agent.timezone),
    )
    starts_until = (
        datetime.combine(
            target_date + timedelta(days=1),
            datetime.min.time(),
            ZoneInfo(agent.timezone),
        )
        if target_date is not None
        else None
    )
    appointments = repository.list_customer_appointments(
        db,
        company.id,
        customer.id,
        starts_from=starts_from.astimezone(UTC),
        starts_until=starts_until.astimezone(UTC) if starts_until else None,
        status="confirmed",
    )
    if not appointments:
        return SchedulingConversationResult(
            responses.appointment_not_found(target_date),
            needs_human=True,
            warnings=["appointment_not_found"],
        )

    appointment = appointments[0]
    items = repository.list_appointment_items(db, company.id, appointment.id)
    service_name = items[0].service_name_snapshot if items else "serviço"
    return SchedulingConversationResult(
        responses.appointment_status(
            service_name,
            appointment.professional_name_snapshot,
            appointment.starts_at,
        )
    )


def _missing_fields(data: dict) -> list[str]:
    missing = []
    if not data.get("service_id"):
        missing.append("service")
    if not data.get("target_date"):
        missing.append("date")
    return missing
