"""Gateway interno e normalizado para eventos de canais externos."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.channels.models import (
    ChannelEvent,
    ChannelEventStatus,
    ChannelEventType,
)
from app.companies.models import Company
from app.conversations.models import (
    Conversation,
    ConversationJob,
    ConversationJobStatus,
    ConversationJobType,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
)
from app.conversations.pipeline import (
    NormalizedInboundMessage,
    accept_inbound_message,
    process_inbound_message,
)
from app.core.database import SessionLocal
from app.core.exceptions import DomainError


class ChannelEventConflictError(DomainError):
    status_code = 409


class _EventBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=50)
    external_event_id: str = Field(min_length=1, max_length=255)
    channel_id: uuid.UUID
    external_message_id: str = Field(min_length=1, max_length=255)
    occurred_at: datetime

    @field_validator("provider", "external_event_id", "external_message_id")
    @classmethod
    def clean_identifier(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Identificador do evento não pode ficar vazio.")
        return value


class InboundChannelEvent(_EventBase):
    event_type: Literal["inbound_message"]
    external_customer_id: str = Field(min_length=1, max_length=255)
    external_customer_username: str | None = Field(default=None, max_length=255)
    external_conversation_id: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=100_000)
    customer_display_name: str | None = Field(default=None, max_length=255)

    @field_validator("external_customer_id", "external_conversation_id", "content")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Campo obrigatório do evento não pode ficar vazio.")
        return value


class DeliveryStatusChannelEvent(_EventBase):
    event_type: Literal["delivery_status"]
    delivery_status: Literal["sent", "delivered", "read", "failed"]


NormalizedChannelEvent = Annotated[
    InboundChannelEvent | DeliveryStatusChannelEvent,
    Field(discriminator="event_type"),
]
_EVENT_ADAPTER = TypeAdapter(NormalizedChannelEvent)


@dataclass(frozen=True)
class GatewayIngestionResult:
    event_id: uuid.UUID
    status: ChannelEventStatus
    outcome: str | None
    message_id: uuid.UUID | None
    duplicate: bool


@dataclass(frozen=True)
class InboundAcceptanceResult:
    event_id: uuid.UUID
    message_id: uuid.UUID
    processing_job_id: uuid.UUID
    duplicate: bool


def parse_simulated_event(payload: dict[str, object]) -> NormalizedChannelEvent:
    """Valida fixtures locais com o mesmo contrato normalizado do futuro adapter."""
    return _EVENT_ADAPTER.validate_python(payload)


def ingest_event(
    db: Session,
    company: Company,
    event: NormalizedChannelEvent,
) -> GatewayIngestionResult:
    """Deduplica e aplica um evento já autenticado/normalizado pelo adapter."""
    audit, duplicate = _get_or_create_audit(db, company.id, event)
    if duplicate and audit.status == ChannelEventStatus.PROCESSED:
        return _result(audit, duplicate=True)
    try:
        if isinstance(event, InboundChannelEvent):
            _ingest_inbound(db, company, audit.id, event)
        else:
            _ingest_delivery_status(db, company, audit.id, event)
    except Exception:
        db.rollback()
        current = db.get(ChannelEvent, audit.id)
        if current is not None:
            current.status = ChannelEventStatus.FAILED
            current.failure_code = "event_processing_failed"
            current.processed_at = datetime.now(UTC)
            db.commit()
        raise
    current = db.get(ChannelEvent, audit.id)
    if current is None:
        raise RuntimeError("Evento de canal desapareceu durante o processamento.")
    return _result(current, duplicate=duplicate)


def accept_inbound_event(
    db: Session,
    company: Company,
    event: InboundChannelEvent,
) -> InboundAcceptanceResult:
    """Persiste evento/mensagem/job antes do ACK, sem executar IA no request."""
    audit, duplicate = _get_or_create_audit(db, company.id, event)
    if duplicate and audit.status == ChannelEventStatus.PROCESSED:
        return _accepted_result(db, audit, duplicate=True)
    try:
        accepted = accept_inbound_message(
            db,
            company,
            NormalizedInboundMessage(
                channel_id=event.channel_id,
                provider=event.provider,
                external_customer_id=event.external_customer_id,
                external_customer_username=event.external_customer_username,
                external_conversation_id=event.external_conversation_id,
                external_message_id=event.external_message_id,
                content=event.content,
                customer_display_name=event.customer_display_name,
                occurred_at=event.occurred_at,
            ),
        )
    except Exception:
        db.rollback()
        current = db.get(ChannelEvent, audit.id)
        if current is not None:
            current.status = ChannelEventStatus.FAILED
            current.failure_code = "event_acceptance_failed"
            current.processed_at = datetime.now(UTC)
            db.commit()
        raise
    current = db.get(ChannelEvent, audit.id, with_for_update=True)
    if current is None:
        raise RuntimeError("Evento inbound desapareceu durante a aceitação.")
    current.message_id = accepted.inbound_message.id
    current.status = ChannelEventStatus.PROCESSED
    current.outcome = "processing_queued"
    current.failure_code = None
    current.processed_at = datetime.now(UTC)
    db.commit()
    return InboundAcceptanceResult(
        event_id=current.id,
        message_id=accepted.inbound_message.id,
        processing_job_id=accepted.processing_job.id,
        duplicate=duplicate,
    )


def _accepted_result(
    db: Session, audit: ChannelEvent, *, duplicate: bool
) -> InboundAcceptanceResult:
    if audit.message_id is None:
        raise RuntimeError("Evento aceito sem mensagem associada.")
    job_id = db.scalar(
        select(ConversationJob.id).where(
            ConversationJob.job_type == ConversationJobType.PROCESS_INBOUND,
            ConversationJob.inbound_message_id == audit.message_id,
        )
    )
    if job_id is None:
        raise RuntimeError("Evento aceito sem job de processamento.")
    return InboundAcceptanceResult(
        event_id=audit.id,
        message_id=audit.message_id,
        processing_job_id=job_id,
        duplicate=duplicate,
    )


def _get_or_create_audit(
    db: Session,
    company_id: uuid.UUID,
    event: NormalizedChannelEvent,
) -> tuple[ChannelEvent, bool]:
    existing = _find_event(db, company_id, event.provider, event.external_event_id)
    if existing is not None:
        _validate_same_event(existing, event)
        return existing, True
    audit = ChannelEvent(
        company_id=company_id,
        channel_id=event.channel_id,
        provider=event.provider,
        external_event_id=event.external_event_id,
        event_type=ChannelEventType(event.event_type),
        status=ChannelEventStatus.RECEIVED,
        external_message_id=event.external_message_id,
        delivery_status=(
            event.delivery_status if isinstance(event, DeliveryStatusChannelEvent) else None
        ),
        occurred_at=event.occurred_at,
    )
    db.add(audit)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_event(db, company_id, event.provider, event.external_event_id)
        if existing is None:
            raise
        _validate_same_event(existing, event)
        return existing, True
    db.refresh(audit)
    return audit, False


def _find_event(
    db: Session, company_id: uuid.UUID, provider: str, external_event_id: str
) -> ChannelEvent | None:
    return db.scalar(
        select(ChannelEvent).where(
            ChannelEvent.company_id == company_id,
            ChannelEvent.provider == provider,
            ChannelEvent.external_event_id == external_event_id,
        )
    )


def _validate_same_event(audit: ChannelEvent, event: NormalizedChannelEvent) -> None:
    if (
        audit.channel_id != event.channel_id
        or audit.event_type != event.event_type
        or audit.external_message_id != event.external_message_id
        or (
            isinstance(event, DeliveryStatusChannelEvent)
            and audit.delivery_status != event.delivery_status
        )
    ):
        raise ChannelEventConflictError(
            "O ID do evento já foi usado com outra identidade normalizada."
        )


def _ingest_inbound(
    db: Session,
    company: Company,
    audit_id: uuid.UUID,
    event: InboundChannelEvent,
) -> None:
    processed = process_inbound_message(
        db,
        company,
        NormalizedInboundMessage(
            channel_id=event.channel_id,
            provider=event.provider,
            external_customer_id=event.external_customer_id,
            external_customer_username=event.external_customer_username,
            external_conversation_id=event.external_conversation_id,
            external_message_id=event.external_message_id,
            content=event.content,
            customer_display_name=event.customer_display_name,
            occurred_at=event.occurred_at,
        ),
    )
    audit = db.get(ChannelEvent, audit_id, with_for_update=True)
    if audit is None:
        raise RuntimeError("Evento inbound não encontrado para conclusão.")
    audit.message_id = processed.inbound_message.id
    audit.status = ChannelEventStatus.PROCESSED
    audit.outcome = processed.action.value
    audit.failure_code = None
    audit.processed_at = datetime.now(UTC)
    db.commit()


def _ingest_delivery_status(
    db: Session,
    company: Company,
    audit_id: uuid.UUID,
    event: DeliveryStatusChannelEvent,
) -> None:
    message = db.scalar(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.company_id == company.id,
            Conversation.channel_id == event.channel_id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.external_provider == event.provider,
            Message.external_message_id == event.external_message_id,
        )
    )
    audit = db.get(ChannelEvent, audit_id, with_for_update=True)
    if audit is None:
        raise RuntimeError("Evento de delivery não encontrado para conclusão.")
    if message is None:
        audit.status = ChannelEventStatus.PENDING_RECONCILIATION
        audit.outcome = "message_not_found"
        audit.failure_code = None
        audit.processed_at = None
        db.commit()
        return

    target = MessageDeliveryStatus(event.delivery_status)
    outcome = _apply_delivery_transition(message, target)
    audit.message_id = message.id
    audit.status = ChannelEventStatus.PROCESSED
    audit.outcome = outcome
    audit.failure_code = None
    audit.processed_at = datetime.now(UTC)
    if target == MessageDeliveryStatus.FAILED and outcome == "status_applied":
        _mark_delivery_job_failed(db, message.id)
    db.commit()


def _apply_delivery_transition(message: Message, target: MessageDeliveryStatus) -> str:
    current = MessageDeliveryStatus(message.delivery_status)
    if current == target:
        return "status_unchanged"
    if target == MessageDeliveryStatus.FAILED:
        if current in {MessageDeliveryStatus.DELIVERED, MessageDeliveryStatus.READ}:
            return "status_ignored"
        message.delivery_status = target
        return "status_applied"
    ranks = {
        MessageDeliveryStatus.PENDING: 0,
        MessageDeliveryStatus.SENT: 1,
        MessageDeliveryStatus.DELIVERED: 2,
        MessageDeliveryStatus.READ: 3,
    }
    if current == MessageDeliveryStatus.FAILED or ranks.get(target, -1) > ranks.get(current, -1):
        message.delivery_status = target
        return "status_applied"
    return "status_ignored"


def _mark_delivery_job_failed(db: Session, message_id: uuid.UUID) -> None:
    job = db.scalar(
        select(ConversationJob)
        .where(
            ConversationJob.job_type == ConversationJobType.DELIVER_OUTBOUND,
            ConversationJob.outbound_message_id == message_id,
        )
        .with_for_update()
    )
    if job is None:
        return
    job.status = ConversationJobStatus.DEAD_LETTER
    job.last_error_code = "provider_delivery_failed"
    job.leased_until = None
    job.completed_at = datetime.now(UTC)


def _result(event: ChannelEvent, *, duplicate: bool) -> GatewayIngestionResult:
    return GatewayIngestionResult(
        event_id=event.id,
        status=ChannelEventStatus(event.status),
        outcome=event.outcome,
        message_id=event.message_id,
        duplicate=duplicate,
    )


def reconcile_pending_delivery_events(*, limit: int = 100) -> int:
    """Reaplica eventos pendentes usando apenas metadados normalizados."""
    with SessionLocal() as db:
        event_ids = list(
            db.scalars(
                select(ChannelEvent.id)
                .where(
                    ChannelEvent.status == ChannelEventStatus.PENDING_RECONCILIATION,
                    ChannelEvent.event_type == ChannelEventType.DELIVERY_STATUS,
                )
                .order_by(ChannelEvent.created_at)
                .limit(limit)
            )
        )
    return sum(_reconcile_event(event_id) for event_id in event_ids)


def _reconcile_event(event_id: uuid.UUID) -> bool:
    with SessionLocal() as db:
        audit = db.get(ChannelEvent, event_id)
        if (
            audit is None
            or audit.status != ChannelEventStatus.PENDING_RECONCILIATION
            or audit.channel_id is None
            or audit.delivery_status is None
        ):
            return False
        company = db.get(Company, audit.company_id)
        if company is None:
            return False
        event = DeliveryStatusChannelEvent(
            event_type="delivery_status",
            provider=audit.provider,
            external_event_id=audit.external_event_id,
            channel_id=audit.channel_id,
            external_message_id=audit.external_message_id,
            delivery_status=audit.delivery_status,
            occurred_at=audit.occurred_at,
        )
        result = ingest_event(db, company, event)
        return result.status == ChannelEventStatus.PROCESSED
