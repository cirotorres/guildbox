"""Consulta de histórico e controle do handoff humano (BR-034..037)."""

import logging
import uuid

from fastapi import APIRouter, Query

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.conversations import outbox, service
from app.conversations.models import (
    ConversationJobStatus,
    ConversationJobType,
    ConversationStatus,
)
from app.conversations.schemas import (
    ConversationOut,
    CustomerOut,
    DeliveryAuthorizationRequest,
    DeliveryPreviewOut,
    HandoffRequest,
    HumanReplyOut,
    HumanReplyRequest,
    MessageOut,
    OutboxJobOut,
    OutboxSummaryOut,
)

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/customers", response_model=list[CustomerOut])
def list_customers(db: DbSession, company: CurrentCompany, _user: CurrentUser) -> list[CustomerOut]:
    return [CustomerOut.model_validate(item) for item in service.list_customers(db, company)]


@router.get("/customers/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> CustomerOut:
    return CustomerOut.model_validate(service.get_customer(db, company, customer_id))


@router.get("/outbox/summary", response_model=OutboxSummaryOut)
def get_outbox_summary(
    db: DbSession, company: CurrentCompany, _user: CurrentUser
) -> OutboxSummaryOut:
    return OutboxSummaryOut.model_validate(outbox.summarize(db, company_id=company.id))


@router.get("/outbox/jobs", response_model=list[OutboxJobOut])
def list_outbox_jobs(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    job_status: ConversationJobStatus | None = None,
    job_type: ConversationJobType | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[OutboxJobOut]:
    return [
        OutboxJobOut.model_validate(job)
        for job in outbox.list_jobs(
            db,
            company_id=company.id,
            status=job_status,
            job_type=job_type,
            limit=limit,
            offset=offset,
        )
    ]


@router.get("/outbox/deliveries", response_model=list[DeliveryPreviewOut])
def list_outbox_deliveries(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    job_status: ConversationJobStatus | None = None,
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[DeliveryPreviewOut]:
    previews = outbox.list_delivery_previews(
        db,
        company_id=company.id,
        status=job_status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return [
        DeliveryPreviewOut(
            job_id=item.job.id,
            conversation_id=item.conversation.id,
            status=item.job.status,
            attempts=item.job.attempts,
            max_attempts=item.job.max_attempts,
            available_at=item.job.available_at,
            completed_at=item.job.completed_at,
            last_error_code=item.job.last_error_code,
            requeue_count=item.job.requeue_count,
            delivery_authorized_at=item.job.delivery_authorized_at,
            message_content=item.message.content,
            message_delivery_status=item.message.delivery_status,
            sender_type=item.message.sender_type,
            author_name=item.message.author_name_snapshot,
            customer_display_name=item.customer.display_name,
            channel_name=item.conversation.channel_name_snapshot,
            created_at=item.job.created_at,
        )
        for item in previews
    ]


@router.post(
    "/outbox/jobs/{job_id}/requeue",
    response_model=OutboxJobOut,
)
def requeue_outbox_job(
    job_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> OutboxJobOut:
    return OutboxJobOut.model_validate(
        outbox.requeue_dead_letter(
            db,
            company_id=company.id,
            job_id=job_id,
            actor=owner,
        )
    )


@router.post(
    "/outbox/jobs/{job_id}/authorize-delivery",
    response_model=OutboxJobOut,
    status_code=202,
)
def authorize_outbox_delivery(
    job_id: uuid.UUID,
    data: DeliveryAuthorizationRequest,
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> OutboxJobOut:
    del data  # Literal[True] exige confirmação explícita no contrato HTTP.
    job = outbox.authorize_delivery(db, company_id=company.id, job_id=job_id, actor=owner)
    try:
        from app.workers.tasks import process_conversation_job

        process_conversation_job.send(str(job.id))
    except Exception:
        logger.warning("Job autorizado %s persistido, mas não despachado.", job.id)
    return OutboxJobOut.model_validate(job)


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    conversation_status: ConversationStatus | None = None,
    customer_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
) -> list[ConversationOut]:
    conversations = service.list_conversations(
        db,
        company,
        status=conversation_status,
        customer_id=customer_id,
        channel_id=channel_id,
    )
    return [ConversationOut.model_validate(item) for item in conversations]


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(service.get_conversation(db, company, conversation_id))


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[MessageOut]:
    messages = service.list_messages(db, company, conversation_id, limit=limit)
    return [MessageOut.model_validate(item) for item in messages]


@router.post(
    "/{conversation_id}/messages",
    response_model=HumanReplyOut,
    status_code=202,
)
def create_human_reply(
    conversation_id: uuid.UUID,
    data: HumanReplyRequest,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> HumanReplyOut:
    result = service.create_human_reply(
        db,
        company,
        user,
        conversation_id,
        content=data.content,
        client_request_id=data.client_request_id,
    )
    job = outbox.enqueue_delivery(
        db,
        company_id=company.id,
        outbound_message_id=result.message.id,
    )
    return HumanReplyOut(
        message=MessageOut.model_validate(result.message),
        job=OutboxJobOut.model_validate(job),
        created=result.created,
    )


@router.post("/{conversation_id}/request-handoff", response_model=ConversationOut)
def request_handoff(
    conversation_id: uuid.UUID,
    data: HandoffRequest,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(
        service.request_handoff(db, company, conversation_id, data.reason)
    )


@router.post("/{conversation_id}/claim", response_model=ConversationOut)
def claim(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(service.claim(db, company, user, conversation_id))


@router.post("/{conversation_id}/release", response_model=ConversationOut)
def release(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(service.release(db, company, user, conversation_id))


@router.post("/{conversation_id}/resume-ai", response_model=ConversationOut)
def resume_ai(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(
        service.resume_ai(db, company, user, conversation_id)
    )


@router.post("/{conversation_id}/close", response_model=ConversationOut)
def close(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> ConversationOut:
    return ConversationOut.model_validate(service.close(db, company, user, conversation_id))


@router.post("/{conversation_id}/reopen", response_model=ConversationOut)
def reopen(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ConversationOut:
    return ConversationOut.model_validate(service.reopen(db, company, conversation_id))


@router.post("/{conversation_id}/reset-memory", response_model=ConversationOut)
def reset_memory(
    conversation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ConversationOut:
    return ConversationOut.model_validate(service.reset_memory(db, company, conversation_id))
