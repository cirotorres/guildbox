"""Consultas do domínio de agendamentos com tenant sempre explícito."""

import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge.models import (
    AvailabilityStatus,
    CatalogItem,
    Knowledge,
    KnowledgeKind,
    KnowledgeStatus,
    ServiceDetails,
)
from app.scheduling.models import (
    Appointment,
    AppointmentDraft,
    AppointmentDraftStatus,
    AppointmentItem,
    AvailabilityBlock,
    AvailabilityRule,
    Professional,
    ProfessionalService,
)


def get_service_for_company(
    db: Session, company_id: uuid.UUID, service_id: uuid.UUID
) -> tuple[Knowledge, CatalogItem, ServiceDetails] | None:
    stmt = (
        select(Knowledge, CatalogItem, ServiceDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .where(Knowledge.id == service_id, Knowledge.company_id == company_id)
    )
    row = db.execute(stmt).one_or_none()
    return tuple(row) if row is not None else None


def get_professional_for_company(
    db: Session, company_id: uuid.UUID, professional_id: uuid.UUID
) -> Professional | None:
    return db.scalar(
        select(Professional).where(
            Professional.id == professional_id,
            Professional.company_id == company_id,
        )
    )


def get_professional_service(
    db: Session,
    company_id: uuid.UUID,
    professional_id: uuid.UUID,
    service_id: uuid.UUID,
) -> ProfessionalService | None:
    return db.scalar(
        select(ProfessionalService).where(
            ProfessionalService.company_id == company_id,
            ProfessionalService.professional_id == professional_id,
            ProfessionalService.service_id == service_id,
        )
    )


def list_professionals_for_service(
    db: Session, company_id: uuid.UUID, service_id: uuid.UUID
) -> list[tuple[Professional, ProfessionalService]]:
    stmt = (
        select(Professional, ProfessionalService)
        .join(
            ProfessionalService,
            ProfessionalService.professional_id == Professional.id,
        )
        .where(
            Professional.company_id == company_id,
            Professional.active.is_(True),
            ProfessionalService.company_id == company_id,
            ProfessionalService.service_id == service_id,
        )
        .order_by(Professional.name)
    )
    return [(row[0], row[1]) for row in db.execute(stmt)]


def list_rules(
    db: Session,
    company_id: uuid.UUID,
    professional_id: uuid.UUID,
    target_date: date,
) -> list[AvailabilityRule]:
    return list(
        db.scalars(
            select(AvailabilityRule)
            .where(
                AvailabilityRule.company_id == company_id,
                AvailabilityRule.professional_id == professional_id,
                AvailabilityRule.weekday == target_date.weekday(),
                AvailabilityRule.active.is_(True),
                (
                    AvailabilityRule.effective_from.is_(None)
                    | (AvailabilityRule.effective_from <= target_date)
                ),
                (
                    AvailabilityRule.effective_until.is_(None)
                    | (AvailabilityRule.effective_until >= target_date)
                ),
            )
            .order_by(AvailabilityRule.start_time)
        )
    )


def has_block_or_appointment_overlap(
    db: Session,
    company_id: uuid.UUID,
    professional_id: uuid.UUID,
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    blocked = db.scalar(
        select(AvailabilityBlock.id)
        .where(
            AvailabilityBlock.company_id == company_id,
            AvailabilityBlock.professional_id == professional_id,
            AvailabilityBlock.starts_at < ends_at,
            AvailabilityBlock.ends_at > starts_at,
        )
        .limit(1)
    )
    if blocked is not None:
        return True

    occupied = db.scalar(
        select(Appointment.id)
        .where(
            Appointment.company_id == company_id,
            Appointment.professional_id == professional_id,
            Appointment.status == "confirmed",
            Appointment.starts_at < ends_at,
            Appointment.ends_at > starts_at,
        )
        .limit(1)
    )
    return occupied is not None


def get_by_idempotency_key(
    db: Session, company_id: uuid.UUID, key: uuid.UUID
) -> Appointment | None:
    return db.scalar(
        select(Appointment).where(
            Appointment.company_id == company_id,
            Appointment.idempotency_key == key,
        )
    )


def list_schedulable_services(
    db: Session, company_id: uuid.UUID
) -> list[tuple[Knowledge, CatalogItem, ServiceDetails]]:
    stmt = (
        select(Knowledge, CatalogItem, ServiceDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.SERVICE,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            CatalogItem.availability != AvailabilityStatus.UNAVAILABLE,
            ServiceDetails.requires_scheduling.is_(True),
            ServiceDetails.duration_minutes.is_not(None),
        )
        .order_by(Knowledge.name)
    )
    return list(db.execute(stmt).tuples())


def list_schedulable_services_for_agent(
    db: Session, company_id: uuid.UUID, agent_id: uuid.UUID
) -> list[tuple[Knowledge, CatalogItem, ServiceDetails]]:
    from app.knowledge.models import KnowledgeBase, agent_knowledge_bases

    base_join = (
        (agent_knowledge_bases.c.knowledge_base_id == KnowledgeBase.id)
        & (agent_knowledge_bases.c.company_id == company_id)
    )
    stmt = (
        select(Knowledge, CatalogItem, ServiceDetails)
        .join(KnowledgeBase, KnowledgeBase.id == Knowledge.knowledge_base_id)
        .join(agent_knowledge_bases, base_join)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .where(
            agent_knowledge_bases.c.agent_id == agent_id,
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.SERVICE,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            CatalogItem.availability != AvailabilityStatus.UNAVAILABLE,
            ServiceDetails.requires_scheduling.is_(True),
            ServiceDetails.duration_minutes.is_not(None),
        )
        .order_by(Knowledge.name)
    )
    return list(db.execute(stmt).tuples())


def deduplicate_schedulable_services_by_name(
    db: Session,
    company_id: uuid.UUID,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> list[tuple[Knowledge, CatalogItem, ServiceDetails]]:
    """Remove nomes duplicados preferindo o item com maior cobertura operacional.

    No MVP é comum o demo ter duas bases associadas ao Agent, por exemplo
    `Agenda Demo GuildBox` e `Barbearia Vintage Demo`, ambas com "Barba
    completa". Para conversa, nomes duplicados confundem a escolha do cliente;
    então mantemos uma opção por nome e preferimos a que possui mais
    profissionais vinculados.
    """
    selected: dict[str, tuple[Knowledge, CatalogItem, ServiceDetails]] = {}
    selected_scores: dict[str, tuple[int, str]] = {}
    for service in services:
        knowledge, _, _ = service
        normalized_name = (knowledge.name or "").casefold().strip()
        if not normalized_name:
            normalized_name = str(knowledge.id)
        professionals_count = len(
            list_professionals_for_service(db, company_id, knowledge.id)
        )
        score = (professionals_count, knowledge.created_at.isoformat())
        if normalized_name not in selected or score > selected_scores[normalized_name]:
            selected[normalized_name] = service
            selected_scores[normalized_name] = score
    return sorted(
        selected.values(),
        key=lambda row: ((row[0].name or "").casefold(), str(row[0].id)),
    )


def get_active_draft_for_conversation(
    db: Session, company_id: uuid.UUID, conversation_id: uuid.UUID
) -> AppointmentDraft | None:
    return db.scalar(
        select(AppointmentDraft)
        .where(
            AppointmentDraft.company_id == company_id,
            AppointmentDraft.conversation_id == conversation_id,
            AppointmentDraft.status.in_(
                [
                    AppointmentDraftStatus.COLLECTING,
                    AppointmentDraftStatus.AWAITING_SLOT,
                    AppointmentDraftStatus.AWAITING_CONFIRMATION,
                ]
            ),
        )
        .order_by(AppointmentDraft.created_at.desc())
        .limit(1)
    )


def list_professionals(
    db: Session, company_id: uuid.UUID, *, include_inactive: bool = True
) -> list[Professional]:
    stmt = select(Professional).where(Professional.company_id == company_id)
    if not include_inactive:
        stmt = stmt.where(Professional.active.is_(True))
    return list(db.scalars(stmt.order_by(Professional.active.desc(), Professional.name)))


def list_professional_services(
    db: Session, company_id: uuid.UUID, professional_id: uuid.UUID
) -> list[tuple[ProfessionalService, Knowledge, ServiceDetails]]:
    stmt = (
        select(ProfessionalService, Knowledge, ServiceDetails)
        .join(Knowledge, Knowledge.id == ProfessionalService.service_id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == ProfessionalService.service_id)
        .where(
            ProfessionalService.company_id == company_id,
            ProfessionalService.professional_id == professional_id,
        )
        .order_by(Knowledge.name)
    )
    return list(db.execute(stmt).tuples())


def list_all_rules(
    db: Session, company_id: uuid.UUID, professional_id: uuid.UUID
) -> list[AvailabilityRule]:
    return list(
        db.scalars(
            select(AvailabilityRule)
            .where(
                AvailabilityRule.company_id == company_id,
                AvailabilityRule.professional_id == professional_id,
            )
            .order_by(
                AvailabilityRule.weekday,
                AvailabilityRule.start_time,
            )
        )
    )


def list_blocks(
    db: Session,
    company_id: uuid.UUID,
    *,
    professional_id: uuid.UUID | None = None,
    starts_from: datetime | None = None,
    ends_until: datetime | None = None,
) -> list[AvailabilityBlock]:
    stmt = select(AvailabilityBlock).where(
        AvailabilityBlock.company_id == company_id
    )
    if professional_id is not None:
        stmt = stmt.where(AvailabilityBlock.professional_id == professional_id)
    if starts_from is not None:
        stmt = stmt.where(AvailabilityBlock.ends_at > starts_from)
    if ends_until is not None:
        stmt = stmt.where(AvailabilityBlock.starts_at < ends_until)
    return list(db.scalars(stmt.order_by(AvailabilityBlock.starts_at)))


def get_block_for_company(
    db: Session, company_id: uuid.UUID, block_id: uuid.UUID
) -> AvailabilityBlock | None:
    return db.scalar(
        select(AvailabilityBlock).where(
            AvailabilityBlock.id == block_id,
            AvailabilityBlock.company_id == company_id,
        )
    )


def list_appointments(
    db: Session,
    company_id: uuid.UUID,
    *,
    starts_from: datetime | None = None,
    starts_until: datetime | None = None,
    professional_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[Appointment]:
    stmt = select(Appointment).where(Appointment.company_id == company_id)
    if starts_from is not None:
        stmt = stmt.where(Appointment.starts_at >= starts_from)
    if starts_until is not None:
        stmt = stmt.where(Appointment.starts_at < starts_until)
    if professional_id is not None:
        stmt = stmt.where(Appointment.professional_id == professional_id)
    if status is not None:
        stmt = stmt.where(Appointment.status == status)
    return list(db.scalars(stmt.order_by(Appointment.starts_at, Appointment.created_at)))


def list_customer_appointments(
    db: Session,
    company_id: uuid.UUID,
    customer_id: uuid.UUID,
    *,
    starts_from: datetime | None = None,
    starts_until: datetime | None = None,
    status: str | None = None,
) -> list[Appointment]:
    stmt = select(Appointment).where(
        Appointment.company_id == company_id,
        Appointment.customer_id == customer_id,
    )
    if starts_from is not None:
        stmt = stmt.where(Appointment.starts_at >= starts_from)
    if starts_until is not None:
        stmt = stmt.where(Appointment.starts_at < starts_until)
    if status is not None:
        stmt = stmt.where(Appointment.status == status)
    return list(db.scalars(stmt.order_by(Appointment.starts_at, Appointment.created_at)))


def get_appointment_for_company(
    db: Session,
    company_id: uuid.UUID,
    appointment_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Appointment | None:
    stmt = select(Appointment).where(
        Appointment.id == appointment_id,
        Appointment.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def list_appointment_items(
    db: Session, company_id: uuid.UUID, appointment_id: uuid.UUID
) -> list[AppointmentItem]:
    return list(
        db.scalars(
            select(AppointmentItem)
            .where(
                AppointmentItem.company_id == company_id,
                AppointmentItem.appointment_id == appointment_id,
            )
            .order_by(AppointmentItem.position)
        )
    )
