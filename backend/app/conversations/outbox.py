"""Outbox durável de conversas, com lease, retry e dead-letter."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.channels.adapters.base import (
    ChannelDeliveryAdapter,
    ChannelDeliveryPermanentError,
    ChannelDeliveryRetryableError,
    ChannelDeliveryUncertainError,
    DeliveryReceipt,
    DeliveryRequest,
)
from app.channels.adapters.zernio_delivery import ZernioDeliveryAdapter
from app.channels.models import Channel, ChannelConnectionStatus
from app.companies.models import Company, User, UserRole
from app.conversations.models import (
    Conversation,
    ConversationJob,
    ConversationJobStatus,
    ConversationJobType,
    Customer,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
)
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import DomainError, NotFoundError

logger = logging.getLogger(__name__)


class RetryableJobError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class PermanentJobError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class OutboxConflictError(DomainError):
    status_code = 409


class DeliveryAuthorizationConflictError(DomainError):
    status_code = 409


@dataclass(frozen=True)
class DeliveryPreview:
    job: ConversationJob
    message: Message
    conversation: Conversation
    customer: Customer


class SimulatedChannelDeliveryAdapter:
    """Adapter sem rede para validar localmente todo o ciclo de entrega."""

    def deliver(self, request: DeliveryRequest) -> DeliveryReceipt:
        return DeliveryReceipt(external_message_id=f"simulated-{request.idempotency_key}")


def get_delivery_adapter(provider: str) -> ChannelDeliveryAdapter:
    """Seleciona adapter somente após todas as travas server-side."""
    settings = get_settings()
    if settings.channel_delivery_mode == "disabled":
        raise RetryableJobError("adapter_unavailable")
    if settings.channel_delivery_mode == "simulated":
        if settings.app_env not in {"development", "test"}:
            raise PermanentJobError("simulated_adapter_forbidden")
        return SimulatedChannelDeliveryAdapter()
    if settings.channel_delivery_mode in {"zernio_manual", "zernio_auto"}:
        if not settings.zernio_send_enabled:
            raise PermanentJobError("zernio_send_disabled")
        if provider != "zernio":
            raise PermanentJobError("provider_not_enabled")
        try:
            return ZernioDeliveryAdapter(
                api_key=settings.zernio_api_key,
                base_url=settings.zernio_base_url,
                timeout_seconds=settings.zernio_timeout_seconds,
            )
        except ValueError as exc:
            raise PermanentJobError("zernio_not_configured") from exc
    raise PermanentJobError("delivery_mode_invalid")


def enqueue_processing(
    db: Session, *, company_id: uuid.UUID, inbound_message_id: uuid.UUID
) -> ConversationJob:
    return _enqueue(
        db,
        company_id=company_id,
        job_type=ConversationJobType.PROCESS_INBOUND,
        inbound_message_id=inbound_message_id,
    )


def enqueue_delivery(
    db: Session, *, company_id: uuid.UUID, outbound_message_id: uuid.UUID
) -> ConversationJob:
    job = _enqueue(
        db,
        company_id=company_id,
        job_type=ConversationJobType.DELIVER_OUTBOUND,
        outbound_message_id=outbound_message_id,
    )
    _dispatch_automatic_delivery(job.id)
    return job


def _dispatch_automatic_delivery(job_id: uuid.UUID) -> None:
    """Acorda o worker no modo automático; o PostgreSQL segue como fonte durável."""
    settings = get_settings()
    if (
        settings.channel_delivery_mode != "zernio_auto"
        or not settings.zernio_send_enabled
        or settings.app_env == "test"
    ):
        return
    try:
        from app.workers.tasks import process_conversation_job

        process_conversation_job.send(str(job_id))
    except Exception:
        logger.warning(
            "Falha ao despachar entrega automática persistida %s.",
            job_id,
        )


def _enqueue(
    db: Session,
    *,
    company_id: uuid.UUID,
    job_type: ConversationJobType,
    inbound_message_id: uuid.UUID | None = None,
    outbound_message_id: uuid.UUID | None = None,
) -> ConversationJob:
    existing = _find_job(
        db,
        job_type=job_type,
        inbound_message_id=inbound_message_id,
        outbound_message_id=outbound_message_id,
    )
    if existing is not None:
        return existing
    settings = get_settings()
    job = ConversationJob(
        company_id=company_id,
        job_type=job_type,
        status=ConversationJobStatus.PENDING,
        inbound_message_id=inbound_message_id,
        outbound_message_id=outbound_message_id,
        max_attempts=settings.conversation_outbox_max_attempts,
        available_at=datetime.now(UTC),
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_job(
            db,
            job_type=job_type,
            inbound_message_id=inbound_message_id,
            outbound_message_id=outbound_message_id,
        )
        if existing is None:
            raise
        return existing
    db.refresh(job)
    return job


def _find_job(
    db: Session,
    *,
    job_type: ConversationJobType,
    inbound_message_id: uuid.UUID | None,
    outbound_message_id: uuid.UUID | None,
) -> ConversationJob | None:
    stmt = select(ConversationJob).where(ConversationJob.job_type == job_type)
    if inbound_message_id is not None:
        stmt = stmt.where(ConversationJob.inbound_message_id == inbound_message_id)
    elif outbound_message_id is not None:
        stmt = stmt.where(ConversationJob.outbound_message_id == outbound_message_id)
    else:
        raise ValueError("Job de conversa exige uma mensagem de referência.")
    return db.scalar(stmt)


def list_due_job_ids(db: Session, *, limit: int | None = None) -> list[uuid.UUID]:
    now = datetime.now(UTC)
    settings = get_settings()
    size = limit or settings.conversation_outbox_batch_size
    eligibility = True
    if settings.channel_delivery_mode == "zernio_manual":
        eligibility = or_(
            ConversationJob.job_type != ConversationJobType.DELIVER_OUTBOUND,
            ConversationJob.delivery_authorized_at.is_not(None),
        )
    elif (
        settings.channel_delivery_mode == "zernio_auto"
        and not settings.zernio_send_enabled
    ):
        eligibility = ConversationJob.job_type != ConversationJobType.DELIVER_OUTBOUND
    return list(
        db.scalars(
            select(ConversationJob.id)
            .where(
                or_(
                    (
                        (ConversationJob.status == ConversationJobStatus.PENDING)
                        & (ConversationJob.available_at <= now)
                    ),
                    (
                        (ConversationJob.status == ConversationJobStatus.PROCESSING)
                        & (ConversationJob.leased_until <= now)
                    ),
                )
            )
            .where(eligibility)
            .order_by(ConversationJob.available_at, ConversationJob.created_at)
            .limit(size)
        )
    )


def list_jobs(
    db: Session,
    *,
    company_id: uuid.UUID,
    status: ConversationJobStatus | None = None,
    job_type: ConversationJobType | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[ConversationJob]:
    stmt = select(ConversationJob).where(ConversationJob.company_id == company_id)
    if status is not None:
        stmt = stmt.where(ConversationJob.status == status)
    if job_type is not None:
        stmt = stmt.where(ConversationJob.job_type == job_type)
    return list(
        db.scalars(
            stmt.order_by(ConversationJob.created_at.desc()).offset(offset).limit(limit)
        )
    )


def list_delivery_previews(
    db: Session,
    *,
    company_id: uuid.UUID,
    status: ConversationJobStatus | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[DeliveryPreview]:
    stmt = (
        select(ConversationJob, Message, Conversation, Customer)
        .join(Message, ConversationJob.outbound_message_id == Message.id)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .join(Customer, Conversation.customer_id == Customer.id)
        .where(
            ConversationJob.company_id == company_id,
            ConversationJob.job_type == ConversationJobType.DELIVER_OUTBOUND,
            Conversation.company_id == company_id,
        )
    )
    if status is not None:
        stmt = stmt.where(ConversationJob.status == status)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.display_name.ilike(pattern),
                Conversation.channel_name_snapshot.ilike(pattern),
                Message.content.ilike(pattern),
                Message.author_name_snapshot.ilike(pattern),
            )
        )
    rows = db.execute(
        stmt.order_by(ConversationJob.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return [
        DeliveryPreview(
            job=job,
            message=message,
            conversation=conversation,
            customer=customer,
        )
        for job, message, conversation, customer in rows
    ]


def summarize(db: Session, *, company_id: uuid.UUID) -> dict[str, object]:
    now = datetime.now(UTC)
    settings = get_settings()
    eligibility = True
    if settings.channel_delivery_mode == "zernio_manual":
        eligibility = or_(
            ConversationJob.job_type != ConversationJobType.DELIVER_OUTBOUND,
            ConversationJob.delivery_authorized_at.is_not(None),
        )
    elif (
        settings.channel_delivery_mode == "zernio_auto"
        and not settings.zernio_send_enabled
    ):
        eligibility = ConversationJob.job_type != ConversationJobType.DELIVER_OUTBOUND
    rows = db.execute(
        select(ConversationJob.status, func.count())
        .where(ConversationJob.company_id == company_id)
        .group_by(ConversationJob.status)
    ).all()
    counts = {str(status): count for status, count in rows}
    due = (
        db.scalar(
            select(func.count())
            .select_from(ConversationJob)
            .where(
                ConversationJob.company_id == company_id,
                or_(
                    (
                        (ConversationJob.status == ConversationJobStatus.PENDING)
                        & (ConversationJob.available_at <= now)
                    ),
                    (
                        (ConversationJob.status == ConversationJobStatus.PROCESSING)
                        & (ConversationJob.leased_until <= now)
                    ),
                ),
                eligibility,
            )
        )
        or 0
    )
    oldest_pending_at = db.scalar(
        select(func.min(ConversationJob.available_at)).where(
            ConversationJob.company_id == company_id,
            ConversationJob.status == ConversationJobStatus.PENDING,
        )
    )
    return {
        "delivery_mode": settings.channel_delivery_mode,
        "pending": counts.get(ConversationJobStatus.PENDING.value, 0),
        "processing": counts.get(ConversationJobStatus.PROCESSING.value, 0),
        "completed": counts.get(ConversationJobStatus.COMPLETED.value, 0),
        "dead_letter": counts.get(ConversationJobStatus.DEAD_LETTER.value, 0),
        "due": due,
        "oldest_pending_at": oldest_pending_at,
    }


def requeue_dead_letter(
    db: Session,
    *,
    company_id: uuid.UUID,
    job_id: uuid.UUID,
    actor: User,
) -> ConversationJob:
    job = db.scalar(
        select(ConversationJob)
        .where(
            ConversationJob.id == job_id,
            ConversationJob.company_id == company_id,
        )
        .with_for_update()
    )
    if job is None:
        raise NotFoundError("Job do outbox não encontrado.")
    if job.status != ConversationJobStatus.DEAD_LETTER:
        raise OutboxConflictError("Somente jobs em dead-letter podem ser reprocessados.")
    if actor.company_id != company_id:
        raise NotFoundError("Job do outbox não encontrado.")
    if job.outbound_message_id is not None:
        message = db.get(Message, job.outbound_message_id)
        if message is None:
            raise OutboxConflictError("A mensagem do job não está mais disponível.")
        if message.delivery_status == MessageDeliveryStatus.FAILED:
            message.delivery_status = MessageDeliveryStatus.PENDING
        elif message.delivery_status != MessageDeliveryStatus.PENDING:
            raise OutboxConflictError("A mensagem não permite uma nova entrega.")
    job.status = ConversationJobStatus.PENDING
    job.attempts = 0
    job.available_at = datetime.now(UTC)
    job.leased_until = None
    job.completed_at = None
    job.requeue_count += 1
    job.last_requeued_at = datetime.now(UTC)
    job.last_requeued_by_user_id = actor.id
    db.commit()
    db.refresh(job)
    return job


def authorize_delivery(
    db: Session,
    *,
    company_id: uuid.UUID,
    job_id: uuid.UUID,
    actor: User,
) -> ConversationJob:
    """Autoriza uma única saída após revisão explícita do Owner."""
    settings = get_settings()
    if settings.channel_delivery_mode != "zernio_manual" or not settings.zernio_send_enabled:
        raise DeliveryAuthorizationConflictError(
            "O envio manual Zernio permanece desativado no ambiente."
        )
    if actor.company_id != company_id or actor.role != UserRole.OWNER:
        raise NotFoundError("Job do outbox não encontrado.")
    job = db.scalar(
        select(ConversationJob)
        .where(
            ConversationJob.id == job_id,
            ConversationJob.company_id == company_id,
        )
        .with_for_update()
    )
    if job is None:
        raise NotFoundError("Job do outbox não encontrado.")
    if job.delivery_authorized_at is not None:
        return job
    if (
        job.job_type != ConversationJobType.DELIVER_OUTBOUND
        or job.status != ConversationJobStatus.PENDING
        or job.outbound_message_id is None
        or job.attempts != 0
    ):
        raise DeliveryAuthorizationConflictError("O job não permite autorização manual de entrega.")
    message = db.get(Message, job.outbound_message_id)
    conversation = db.get(Conversation, message.conversation_id) if message is not None else None
    channel = (
        db.get(Channel, conversation.channel_id)
        if conversation is not None and conversation.channel_id is not None
        else None
    )
    if (
        message is None
        or message.direction != MessageDirection.OUTBOUND
        or message.delivery_status != MessageDeliveryStatus.PENDING
        or conversation is None
        or conversation.company_id != company_id
        or conversation.external_provider != "zernio"
        or channel is None
        or not channel.external_account_id
    ):
        raise DeliveryAuthorizationConflictError(
            "A mensagem não possui contexto Zernio válido para entrega."
        )
    job.delivery_authorized_at = datetime.now(UTC)
    job.delivery_authorized_by_user_id = actor.id
    db.commit()
    db.refresh(job)
    return job


def execute_job_by_id(
    job_id: uuid.UUID,
    *,
    adapter: ChannelDeliveryAdapter | None = None,
) -> bool:
    """Executa uma tentativa em sessão própria; retorna True somente ao concluir."""
    with SessionLocal() as db:
        job = _claim(db, job_id)
        if job is None:
            return False
        try:
            if job.job_type == ConversationJobType.PROCESS_INBOUND:
                _process_inbound(db, job)
            elif job.job_type == ConversationJobType.DELIVER_OUTBOUND:
                _deliver_outbound(db, job, adapter=adapter)
            else:
                raise PermanentJobError("unsupported_job_type")
        except PermanentJobError as exc:
            _fail_or_retry(db, job.id, exc.code, permanent=True)
            return False
        except ChannelDeliveryPermanentError as exc:
            _fail_or_retry(db, job.id, exc.code, permanent=True)
            return False
        except ChannelDeliveryUncertainError as exc:
            _fail_or_retry(db, job.id, exc.code, permanent=True, delivery_uncertain=True)
            return False
        except ChannelDeliveryRetryableError as exc:
            _fail_or_retry(db, job.id, exc.code, permanent=False)
            return False
        except RetryableJobError as exc:
            _fail_or_retry(db, job.id, exc.code, permanent=False)
            return False
        except Exception:
            db.rollback()
            _fail_or_retry(db, job.id, "internal_error", permanent=False)
            return False
        _complete(db, job.id)
        return True


def drain_due_jobs(*, limit: int | None = None) -> int:
    """Varre jobs vencidos; pode ser chamado periodicamente pelo Dramatiq."""
    with SessionLocal() as db:
        job_ids = list_due_job_ids(db, limit=limit)
    return sum(execute_job_by_id(job_id) for job_id in job_ids)


def _claim(db: Session, job_id: uuid.UUID) -> ConversationJob | None:
    now = datetime.now(UTC)
    settings = get_settings()
    job = db.scalar(select(ConversationJob).where(ConversationJob.id == job_id).with_for_update())
    if job is None:
        db.rollback()
        return None
    if (
        settings.channel_delivery_mode == "zernio_manual"
        and job.job_type == ConversationJobType.DELIVER_OUTBOUND
        and job.delivery_authorized_at is None
    ):
        db.rollback()
        return None
    if (
        settings.channel_delivery_mode == "zernio_auto"
        and not settings.zernio_send_enabled
        and job.job_type == ConversationJobType.DELIVER_OUTBOUND
    ):
        db.rollback()
        return None
    is_due = (job.status == ConversationJobStatus.PENDING and job.available_at <= now) or (
        job.status == ConversationJobStatus.PROCESSING
        and job.leased_until is not None
        and job.leased_until <= now
    )
    if not is_due:
        db.rollback()
        return None
    job.status = ConversationJobStatus.PROCESSING
    job.attempts += 1
    job.leased_until = now + timedelta(seconds=settings.conversation_outbox_lease_seconds)
    db.commit()
    db.refresh(job)
    return job


def _process_inbound(db: Session, job: ConversationJob) -> None:
    from app.conversations.pipeline import (  # evita ciclo com o enqueue
        NormalizedInboundMessage,
        ProcessingAction,
        process_inbound_message,
    )

    message = db.get(Message, job.inbound_message_id)
    if message is None:
        raise PermanentJobError("inbound_message_missing")
    if message.automation_completed_at is not None:
        return
    conversation = db.get(Conversation, message.conversation_id)
    if conversation is None or conversation.company_id != job.company_id:
        raise PermanentJobError("conversation_missing")
    customer = db.get(Customer, conversation.customer_id)
    company = db.get(Company, job.company_id)
    if customer is None or company is None or conversation.channel_id is None:
        raise PermanentJobError("inbound_context_missing")
    required = (
        message.external_provider,
        message.external_message_id,
        customer.external_customer_id,
        conversation.external_conversation_id,
    )
    if any(not value for value in required):
        raise PermanentJobError("external_identity_missing")
    result = process_inbound_message(
        db,
        company,
        NormalizedInboundMessage(
            channel_id=conversation.channel_id,
            provider=message.external_provider or "",
            external_customer_id=customer.external_customer_id or "",
            external_customer_username=customer.external_username,
            external_conversation_id=conversation.external_conversation_id or "",
            external_message_id=message.external_message_id or "",
            content=message.content,
            customer_display_name=customer.display_name,
            occurred_at=message.occurred_at,
        ),
    )
    if result.action == ProcessingAction.PROCESSING_DEFERRED:
        raise RetryableJobError("conversation_busy")


def _deliver_outbound(
    db: Session,
    job: ConversationJob,
    *,
    adapter: ChannelDeliveryAdapter | None,
) -> None:
    message = db.get(Message, job.outbound_message_id)
    if message is None:
        raise PermanentJobError("outbound_message_missing")
    if message.delivery_status in {
        MessageDeliveryStatus.SENT,
        MessageDeliveryStatus.DELIVERED,
        MessageDeliveryStatus.READ,
    }:
        return
    if (
        message.direction != MessageDirection.OUTBOUND
        or message.delivery_status != MessageDeliveryStatus.PENDING
    ):
        raise PermanentJobError("outbound_not_deliverable")
    conversation = db.get(Conversation, message.conversation_id)
    if conversation is None or conversation.company_id != job.company_id:
        raise PermanentJobError("conversation_missing")
    customer = db.get(Customer, conversation.customer_id)
    channel = db.get(Channel, conversation.channel_id)
    required = (
        conversation.external_provider,
        conversation.external_conversation_id,
        customer.external_customer_id if customer else None,
    )
    if channel is None or any(not value for value in required):
        raise PermanentJobError("delivery_context_missing")
    if not channel.is_active:
        raise PermanentJobError("channel_inactive")
    if channel.connection_status != ChannelConnectionStatus.CONNECTED:
        raise PermanentJobError("channel_not_connected")
    if channel.can_post is False:
        raise PermanentJobError("channel_posting_forbidden")
    selected_adapter = adapter or get_delivery_adapter(conversation.external_provider or "")
    receipt = selected_adapter.deliver(
        DeliveryRequest(
            provider=conversation.external_provider or "",
            channel_type=str(channel.type),
            channel_external_account_id=channel.external_account_id,
            recipient_external_id=customer.external_customer_id if customer else "",
            conversation_external_id=conversation.external_conversation_id or "",
            content=message.content,
            idempotency_key=str(message.id),
        )
    )
    _apply_receipt(message, receipt, conversation.external_provider or "")
    db.commit()
    # Um webhook pode chegar enquanto a chamada HTTP de envio ainda está em
    # curso. Depois de persistir o receipt, reaplicamos eventos órfãos.
    from app.channels.gateway import reconcile_pending_delivery_events

    reconcile_pending_delivery_events(limit=100)


def _apply_receipt(message: Message, receipt: DeliveryReceipt, provider: str) -> None:
    external_id = receipt.external_message_id.strip()
    if not external_id or len(external_id) > 255:
        raise PermanentJobError("invalid_delivery_receipt")
    message.external_provider = provider[:50]
    message.external_message_id = external_id
    message.delivery_status = MessageDeliveryStatus.SENT


def _complete(db: Session, job_id: uuid.UUID) -> None:
    db.expire_all()
    job = db.get(ConversationJob, job_id, with_for_update=True)
    if job is None:
        return
    if job.status == ConversationJobStatus.DEAD_LETTER:
        db.rollback()
        return
    if job.status != ConversationJobStatus.PROCESSING:
        db.rollback()
        return
    job.status = ConversationJobStatus.COMPLETED
    job.completed_at = datetime.now(UTC)
    job.leased_until = None
    job.last_error_code = None
    db.commit()


def _fail_or_retry(
    db: Session,
    job_id: uuid.UUID,
    code: str,
    *,
    permanent: bool,
    delivery_uncertain: bool = False,
) -> None:
    job = db.get(ConversationJob, job_id, with_for_update=True)
    if job is None:
        return
    settings = get_settings()
    now = datetime.now(UTC)
    job.last_error_code = code[:50]
    job.leased_until = None
    if permanent or job.attempts >= job.max_attempts:
        job.status = ConversationJobStatus.DEAD_LETTER
        job.completed_at = now
        if job.outbound_message_id is not None and not delivery_uncertain:
            message = db.get(Message, job.outbound_message_id)
            if message is not None and message.delivery_status == MessageDeliveryStatus.PENDING:
                message.delivery_status = MessageDeliveryStatus.FAILED
    else:
        delay = min(
            settings.conversation_outbox_retry_base_seconds * (2 ** (job.attempts - 1)),
            settings.conversation_outbox_retry_max_seconds,
        )
        job.status = ConversationJobStatus.PENDING
        job.available_at = now + timedelta(seconds=delay)
    db.commit()
