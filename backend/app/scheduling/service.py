"""Motor determinístico de disponibilidade e criação de agendamentos."""

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company, User
from app.conversations.models import (
    Conversation,
    Customer,
    Message,
    MessageDirection,
    MessageSenderType,
)
from app.core.exceptions import DomainError, NotFoundError
from app.knowledge.models import AvailabilityStatus, KnowledgeStatus
from app.scheduling import repository
from app.scheduling.models import (
    Appointment,
    AppointmentItem,
    AppointmentStatus,
    AvailabilityBlock,
    AvailabilityRule,
    Professional,
    ProfessionalService,
)
from app.scheduling.schemas import (
    AppointmentCancel,
    AppointmentCreateCommand,
    AppointmentItemOut,
    AppointmentManualCreate,
    AppointmentOut,
    AvailabilityBlockCreate,
    AvailabilityBlockOut,
    AvailabilityRuleOut,
    AvailableSlot,
    ProfessionalAvailabilityUpdate,
    ProfessionalCreate,
    ProfessionalOut,
    ProfessionalServiceOut,
    ProfessionalServicesUpdate,
    ProfessionalUpdate,
    SchedulableServiceOut,
)


class AppointmentConflictError(DomainError):
    status_code = 409


def _service_context(db: Session, company: Company, service_id: uuid.UUID):
    context = repository.get_service_for_company(db, company.id, service_id)
    if context is None:
        raise NotFoundError("Serviço não encontrado.")
    knowledge, catalog, details = context
    if knowledge.status != KnowledgeStatus.ACTIVE:
        raise DomainError("O serviço está arquivado.")
    if catalog.availability == AvailabilityStatus.UNAVAILABLE:
        raise DomainError("O serviço não está disponível.")
    if not details.requires_scheduling:
        raise DomainError("O serviço não está habilitado para agendamento.")
    if details.duration_minutes is None:
        raise DomainError("O serviço precisa ter duração para ser agendado.")
    return knowledge, catalog, details


def _local_window(rule, target_date: date, timezone: ZoneInfo) -> tuple[datetime, datetime]:
    return (
        datetime.combine(target_date, rule.start_time, timezone),
        datetime.combine(target_date, rule.end_time, timezone),
    )


def _fits_availability(
    db: Session,
    company_id: uuid.UUID,
    professional_id: uuid.UUID,
    starts_at: datetime,
    ends_at: datetime,
    timezone: ZoneInfo,
) -> bool:
    local_start = starts_at.astimezone(timezone)
    local_end = ends_at.astimezone(timezone)
    if local_start.date() != local_end.date():
        return False
    rules = repository.list_rules(
        db, company_id, professional_id, local_start.date()
    )
    inside_rule = any(
        window_start <= local_start and local_end <= window_end
        for window_start, window_end in (
            _local_window(rule, local_start.date(), timezone) for rule in rules
        )
    )
    if not inside_rule:
        return False
    return not repository.has_block_or_appointment_overlap(
        db, company_id, professional_id, starts_at, ends_at
    )


def list_available_slots(
    db: Session,
    company: Company,
    service_id: uuid.UUID,
    target_date: date,
    *,
    professional_id: uuid.UUID | None = None,
    step_minutes: int = 15,
    limit: int = 20,
    now: datetime | None = None,
) -> list[AvailableSlot]:
    """Calcula slots sem consultar ou confiar no LLM."""
    if step_minutes <= 0 or limit <= 0:
        raise DomainError("Intervalo e limite precisam ser positivos.")
    _, _, details = _service_context(db, company, service_id)
    candidates = repository.list_professionals_for_service(db, company.id, service_id)
    if professional_id is not None:
        candidates = [item for item in candidates if item[0].id == professional_id]
        if not candidates:
            raise NotFoundError("Profissional não encontrado para este serviço.")

    current = (now or datetime.now(UTC)).astimezone(UTC)
    slots: list[AvailableSlot] = []
    for professional, link in candidates:
        timezone = ZoneInfo(professional.timezone)
        duration = link.duration_override_minutes or details.duration_minutes
        assert duration is not None
        for rule in repository.list_rules(db, company.id, professional.id, target_date):
            candidate, window_end = _local_window(rule, target_date, timezone)
            while candidate + timedelta(minutes=duration) <= window_end:
                ends_at = candidate + timedelta(minutes=duration)
                if (
                    candidate.astimezone(UTC) > current
                    and _fits_availability(
                        db,
                        company.id,
                        professional.id,
                        candidate,
                        ends_at,
                        timezone,
                    )
                ):
                    slots.append(
                        AvailableSlot(
                            professional_id=professional.id,
                            professional_name=professional.name,
                            starts_at=candidate,
                            ends_at=ends_at,
                            timezone=professional.timezone,
                            duration_minutes=duration,
                        )
                    )
                candidate += timedelta(minutes=step_minutes)

    slots.sort(key=lambda slot: (slot.starts_at, slot.professional_name))
    return slots[:limit]


def _require_owned_reference(
    db: Session, model, company_id: uuid.UUID, object_id: uuid.UUID | None, label: str
) -> object | None:
    if object_id is None:
        return None
    item = db.get(model, object_id)
    if item is None or getattr(item, "company_id", None) != company_id:
        raise NotFoundError(f"{label} não encontrado.")
    return item


def create_confirmed_appointment(
    db: Session,
    company: Company,
    command: AppointmentCreateCommand,
) -> Appointment:
    """Valida referências, disponibilidade e snapshots antes da reserva."""
    if command.idempotency_key is not None:
        existing = repository.get_by_idempotency_key(
            db, company.id, command.idempotency_key
        )
        if existing is not None:
            return existing

    knowledge, catalog, details = _service_context(db, company, command.service_id)
    professional = repository.get_professional_for_company(
        db, company.id, command.professional_id
    )
    if professional is None or not professional.active:
        raise NotFoundError("Profissional não encontrado.")
    link = repository.get_professional_service(
        db, company.id, professional.id, command.service_id
    )
    if link is None:
        raise DomainError("O profissional não executa este serviço.")

    customer = _require_owned_reference(
        db, Customer, company.id, command.customer_id, "Cliente"
    )
    conversation = _require_owned_reference(
        db, Conversation, company.id, command.conversation_id, "Conversa"
    )
    _require_owned_reference(db, User, company.id, command.created_by_user_id, "Usuário")
    agent = _require_owned_reference(
        db, Agent, company.id, command.created_by_agent_id, "Agente"
    )
    if (
        conversation is not None
        and agent is not None
        and conversation.agent_id != agent.id
    ):
        raise DomainError("O agente não é o responsável pela conversa informada.")
    if command.confirmation_message_id is not None:
        confirmation = db.get(Message, command.confirmation_message_id)
        if confirmation is None:
            raise NotFoundError("Mensagem de confirmação não encontrada.")
        if (
            command.conversation_id is None
            or confirmation.conversation_id != command.conversation_id
        ):
            raise DomainError("A confirmação não pertence à conversa informada.")
        if (
            confirmation.direction != MessageDirection.INBOUND
            or confirmation.sender_type != MessageSenderType.CUSTOMER
        ):
            raise DomainError("A confirmação precisa ser uma mensagem do cliente.")

    timezone = ZoneInfo(professional.timezone)
    starts_at = command.starts_at.astimezone(timezone)
    duration = link.duration_override_minutes or details.duration_minutes
    assert duration is not None
    ends_at = starts_at + timedelta(minutes=duration)
    if starts_at <= datetime.now(timezone):
        raise DomainError("O agendamento precisa estar no futuro.")
    if not _fits_availability(
        db,
        company.id,
        professional.id,
        starts_at,
        ends_at,
        timezone,
    ):
        raise AppointmentConflictError("O horário não está mais disponível.")

    appointment = Appointment(
        company_id=company.id,
        professional_id=professional.id,
        customer_id=command.customer_id,
        conversation_id=command.conversation_id,
        created_by_user_id=command.created_by_user_id,
        created_by_agent_id=command.created_by_agent_id,
        confirmation_message_id=command.confirmation_message_id,
        starts_at=starts_at,
        ends_at=ends_at,
        timezone=professional.timezone,
        source=command.source,
        customer_name_snapshot=(
            customer.display_name
            if customer is not None and customer.display_name
            else command.customer_name
        ),
        customer_contact_snapshot=command.customer_contact,
        professional_name_snapshot=professional.name,
        notes=command.notes,
        idempotency_key=command.idempotency_key,
    )
    try:
        db.add(appointment)
        db.flush()
        db.add(
            AppointmentItem(
                company_id=company.id,
                appointment_id=appointment.id,
                service_id=knowledge.id,
                service_name_snapshot=knowledge.name or "Serviço",
                quantity=1,
                duration_minutes=duration,
                unit_price=catalog.price_amount,
                currency=catalog.currency,
                position=0,
            )
        )
        db.commit()
        db.refresh(appointment)
        return appointment
    except IntegrityError as exc:
        db.rollback()
        if command.idempotency_key is not None:
            existing = repository.get_by_idempotency_key(
                db, company.id, command.idempotency_key
            )
            if existing is not None:
                return existing
        raise AppointmentConflictError(
            "O horário foi ocupado por outro agendamento."
        ) from exc


def list_schedulable_services(
    db: Session, company: Company
) -> list[SchedulableServiceOut]:
    return [
        SchedulableServiceOut(
            id=knowledge.id,
            knowledge_base_id=knowledge.knowledge_base_id,
            name=knowledge.name or "Serviço",
            description=catalog.description,
            price_mode=str(catalog.price_mode),
            price_amount=catalog.price_amount,
            currency=catalog.currency,
            duration_minutes=details.duration_minutes or 0,
        )
        for knowledge, catalog, details in repository.list_schedulable_services(
            db, company.id
        )
    ]


def _professional_out(
    db: Session, company: Company, professional: Professional
) -> ProfessionalOut:
    services = [
        ProfessionalServiceOut(
            service_id=link.service_id,
            service_name=knowledge.name or "Serviço",
            duration_minutes=link.duration_override_minutes
            or details.duration_minutes
            or 0,
            duration_override_minutes=link.duration_override_minutes,
        )
        for link, knowledge, details in repository.list_professional_services(
            db, company.id, professional.id
        )
    ]
    rules = [
        AvailabilityRuleOut.model_validate(rule)
        for rule in repository.list_all_rules(db, company.id, professional.id)
    ]
    return ProfessionalOut(
        id=professional.id,
        company_id=professional.company_id,
        name=professional.name,
        timezone=professional.timezone,
        active=professional.active,
        services=services,
        availability_rules=rules,
        created_at=professional.created_at,
        updated_at=professional.updated_at,
    )


def list_professionals(
    db: Session, company: Company, *, include_inactive: bool = True
) -> list[ProfessionalOut]:
    return [
        _professional_out(db, company, professional)
        for professional in repository.list_professionals(
            db, company.id, include_inactive=include_inactive
        )
    ]


def get_professional(
    db: Session, company: Company, professional_id: uuid.UUID
) -> Professional:
    professional = repository.get_professional_for_company(
        db, company.id, professional_id
    )
    if professional is None:
        raise NotFoundError("Profissional não encontrado.")
    return professional


def _save_professional(
    db: Session, company: Company, professional: Professional
) -> ProfessionalOut:
    try:
        db.add(professional)
        db.commit()
        db.refresh(professional)
    except IntegrityError as exc:
        db.rollback()
        raise AppointmentConflictError(
            "Já existe um profissional com este nome."
        ) from exc
    return _professional_out(db, company, professional)


def create_professional(
    db: Session, company: Company, data: ProfessionalCreate
) -> ProfessionalOut:
    return _save_professional(
        db,
        company,
        Professional(
            company_id=company.id,
            name=data.name,
            timezone=data.timezone,
            active=True,
        ),
    )


def update_professional(
    db: Session,
    company: Company,
    professional_id: uuid.UUID,
    data: ProfessionalUpdate,
) -> ProfessionalOut:
    professional = get_professional(db, company, professional_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(professional, field, value)
    return _save_professional(db, company, professional)


def replace_professional_services(
    db: Session,
    company: Company,
    professional_id: uuid.UUID,
    data: ProfessionalServicesUpdate,
) -> ProfessionalOut:
    professional = get_professional(db, company, professional_id)
    for assignment in data.services:
        _service_context(db, company, assignment.service_id)
    db.execute(
        delete(ProfessionalService).where(
            ProfessionalService.company_id == company.id,
            ProfessionalService.professional_id == professional.id,
        )
    )
    db.add_all(
        [
            ProfessionalService(
                company_id=company.id,
                professional_id=professional.id,
                service_id=assignment.service_id,
                duration_override_minutes=assignment.duration_override_minutes,
            )
            for assignment in data.services
        ]
    )
    db.commit()
    return _professional_out(db, company, professional)


def _validate_rule_overlaps(data: ProfessionalAvailabilityUpdate) -> None:
    by_weekday: dict[int, list] = {}
    for rule in data.rules:
        by_weekday.setdefault(rule.weekday, []).append(rule)
    for rules in by_weekday.values():
        ordered = sorted(rules, key=lambda item: item.start_time)
        if any(
            current.end_time > following.start_time
            for current, following in zip(ordered, ordered[1:], strict=False)
        ):
            raise DomainError("As janelas de disponibilidade não podem se sobrepor.")


def replace_professional_availability(
    db: Session,
    company: Company,
    professional_id: uuid.UUID,
    data: ProfessionalAvailabilityUpdate,
) -> ProfessionalOut:
    professional = get_professional(db, company, professional_id)
    _validate_rule_overlaps(data)
    db.execute(
        delete(AvailabilityRule).where(
            AvailabilityRule.company_id == company.id,
            AvailabilityRule.professional_id == professional.id,
        )
    )
    db.add_all(
        [
            AvailabilityRule(
                company_id=company.id,
                professional_id=professional.id,
                weekday=rule.weekday,
                start_time=rule.start_time,
                end_time=rule.end_time,
                effective_from=rule.effective_from,
                effective_until=rule.effective_until,
                active=True,
            )
            for rule in data.rules
        ]
    )
    db.commit()
    return _professional_out(db, company, professional)


def list_availability_blocks(
    db: Session,
    company: Company,
    *,
    professional_id: uuid.UUID | None = None,
    starts_from: datetime | None = None,
    ends_until: datetime | None = None,
) -> list[AvailabilityBlockOut]:
    if professional_id is not None:
        get_professional(db, company, professional_id)
    return [
        AvailabilityBlockOut.model_validate(block)
        for block in repository.list_blocks(
            db,
            company.id,
            professional_id=professional_id,
            starts_from=starts_from,
            ends_until=ends_until,
        )
    ]


def create_availability_block(
    db: Session, company: Company, data: AvailabilityBlockCreate
) -> AvailabilityBlockOut:
    get_professional(db, company, data.professional_id)
    block = AvailabilityBlock(company_id=company.id, **data.model_dump())
    db.add(block)
    db.commit()
    db.refresh(block)
    return AvailabilityBlockOut.model_validate(block)


def delete_availability_block(
    db: Session, company: Company, block_id: uuid.UUID
) -> None:
    block = repository.get_block_for_company(db, company.id, block_id)
    if block is None:
        raise NotFoundError("Bloqueio não encontrado.")
    db.delete(block)
    db.commit()


def _appointment_out(
    db: Session, company: Company, appointment: Appointment
) -> AppointmentOut:
    conversation = None
    if appointment.conversation_id is not None:
        conversation = db.get(Conversation, appointment.conversation_id)
        if conversation is not None and conversation.company_id != company.id:
            conversation = None
    channel_type = conversation.channel_type_snapshot if conversation else None
    channel_name = conversation.channel_name_snapshot if conversation else None
    channel_label = _channel_label(channel_type, channel_name)
    return AppointmentOut(
        id=appointment.id,
        professional_id=appointment.professional_id,
        customer_id=appointment.customer_id,
        conversation_id=appointment.conversation_id,
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        timezone=appointment.timezone,
        status=AppointmentStatus(appointment.status),
        source=appointment.source,
        customer_name=appointment.customer_name_snapshot,
        customer_contact=_friendly_customer_contact(db, appointment),
        channel_type=channel_type,
        channel_name=channel_name,
        channel_label=channel_label,
        professional_name=appointment.professional_name_snapshot,
        notes=appointment.notes,
        items=[
            AppointmentItemOut(
                id=item.id,
                service_id=item.service_id,
                service_name=item.service_name_snapshot,
                quantity=item.quantity,
                duration_minutes=item.duration_minutes,
                unit_price=item.unit_price,
                currency=item.currency,
            )
            for item in repository.list_appointment_items(
                db, company.id, appointment.id
            )
        ],
        confirmed_at=appointment.confirmed_at,
        cancelled_at=appointment.cancelled_at,
        cancelled_by_user_id=appointment.cancelled_by_user_id,
        cancellation_reason=appointment.cancellation_reason,
        created_at=appointment.created_at,
    )


def _channel_label(channel_type: str | None, channel_name: str | None) -> str | None:
    if channel_type is None and channel_name is None:
        return None
    type_label = {
        "instagram": "Instagram",
        "whatsapp": "WhatsApp",
    }.get(channel_type or "", channel_type or "Canal")
    if channel_name:
        return f"{type_label} · {channel_name}"
    return type_label


def _friendly_customer_contact(db: Session, appointment: Appointment) -> str | None:
    if appointment.customer_id is not None:
        customer = db.get(Customer, appointment.customer_id)
        if customer is not None and customer.external_username:
            username = customer.external_username.strip()
            return username if username.startswith("@") else f"@{username}"
    return appointment.customer_contact_snapshot


def list_appointments(
    db: Session,
    company: Company,
    *,
    starts_from: datetime | None = None,
    starts_until: datetime | None = None,
    professional_id: uuid.UUID | None = None,
    status: AppointmentStatus | None = None,
) -> list[AppointmentOut]:
    if professional_id is not None:
        get_professional(db, company, professional_id)
    return [
        _appointment_out(db, company, appointment)
        for appointment in repository.list_appointments(
            db,
            company.id,
            starts_from=starts_from,
            starts_until=starts_until,
            professional_id=professional_id,
            status=status.value if status is not None else None,
        )
    ]


def get_appointment(
    db: Session, company: Company, appointment_id: uuid.UUID
) -> AppointmentOut:
    appointment = repository.get_appointment_for_company(
        db, company.id, appointment_id
    )
    if appointment is None:
        raise NotFoundError("Agendamento não encontrado.")
    return _appointment_out(db, company, appointment)


def create_manual_appointment(
    db: Session,
    company: Company,
    user: User,
    data: AppointmentManualCreate,
) -> AppointmentOut:
    professional = get_professional(db, company, data.professional_id)
    appointment = create_confirmed_appointment(
        db,
        company,
        AppointmentCreateCommand(
            service_id=data.service_id,
            professional_id=data.professional_id,
            starts_at=data.starts_at,
            timezone=professional.timezone,
            customer_name=data.customer_name,
            customer_contact=data.customer_contact,
            created_by_user_id=user.id,
            source="manual",
            notes=data.notes,
            idempotency_key=data.idempotency_key,
        ),
    )
    return _appointment_out(db, company, appointment)


def cancel_appointment(
    db: Session,
    company: Company,
    user: User,
    appointment_id: uuid.UUID,
    data: AppointmentCancel,
) -> AppointmentOut:
    appointment = repository.get_appointment_for_company(
        db, company.id, appointment_id, for_update=True
    )
    if appointment is None:
        raise NotFoundError("Agendamento não encontrado.")
    if appointment.status == AppointmentStatus.CANCELLED:
        return _appointment_out(db, company, appointment)
    if appointment.status != AppointmentStatus.CONFIRMED:
        raise AppointmentConflictError(
            "Somente agendamentos confirmados podem ser cancelados."
        )
    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = datetime.now(UTC)
    appointment.cancelled_by_user_id = user.id
    appointment.cancellation_reason = data.reason
    db.commit()
    db.refresh(appointment)
    return _appointment_out(db, company, appointment)


def delete_appointment(
    db: Session,
    company: Company,
    appointment_id: uuid.UUID,
) -> None:
    appointment = repository.get_appointment_for_company(
        db, company.id, appointment_id, for_update=True
    )
    if appointment is None:
        raise NotFoundError("Agendamento não encontrado.")
    if appointment.status != AppointmentStatus.CANCELLED:
        raise AppointmentConflictError(
            "Somente agendamentos cancelados podem ser excluídos."
        )
    db.execute(
        delete(AppointmentItem).where(
            AppointmentItem.company_id == company.id,
            AppointmentItem.appointment_id == appointment.id,
        )
    )
    db.delete(appointment)
    db.commit()
