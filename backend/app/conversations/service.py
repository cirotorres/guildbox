"""Regras do histórico operacional, deduplicação e handoff humano."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
from app.ai.validator import HUMAN_OFFER_WARNING
from app.channels import repository as channel_repository
from app.companies.models import Company, User, UserRole
from app.conversations import repository
from app.conversations.models import (
    Conversation,
    ConversationStatus,
    Customer,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    MessageSenderType,
)
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError, PermissionDeniedError
from app.scheduling.agent_v2 import sessions as scheduling_agent_sessions
from app.scheduling.agent_v2.types import SchedulingAgentSessionState


class ConversationConflictError(DomainError):
    status_code = 409


@dataclass(frozen=True)
class MessageAppendResult:
    message: Message
    created: bool


def _required_external(value: str, field: str) -> str:
    value = value.strip()
    if not value:
        raise DomainError(f"{field} não pode ficar vazio.")
    if len(value) > 255:
        raise DomainError(f"{field} excede o limite permitido.")
    return value


def upsert_external_customer(
    db: Session,
    company: Company,
    *,
    provider: str,
    external_customer_id: str,
    external_username: str | None = None,
    display_name: str | None = None,
) -> Customer:
    """Ponto interno para adapters; não é exposto como criação no dashboard."""
    provider = _required_external(provider, "Provedor")
    external_customer_id = _required_external(external_customer_id, "ID externo")
    customer = repository.get_external_customer(db, company.id, provider, external_customer_id)
    now = datetime.now(UTC)
    if customer is not None:
        if display_name and display_name.strip():
            customer.display_name = display_name.strip()[:255]
        if external_username and external_username.strip():
            customer.external_username = _normalize_external_username(external_username)
        customer.last_seen_at = now
        db.commit()
        db.refresh(customer)
        return customer

    customer = Customer(
        company_id=company.id,
        display_name=display_name.strip()[:255] if display_name and display_name.strip() else None,
        external_provider=provider,
        external_customer_id=external_customer_id,
        external_username=(
            _normalize_external_username(external_username)
            if external_username and external_username.strip()
            else None
        ),
        last_seen_at=now,
    )
    db.add(customer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = repository.get_external_customer(db, company.id, provider, external_customer_id)
        if existing is None:
            raise
        return existing
    db.refresh(customer)
    return customer


def _normalize_external_username(value: str) -> str:
    value = value.strip()
    if value.startswith("@"):
        value = value[1:]
    return value[:255]


def open_external_conversation(
    db: Session,
    company: Company,
    *,
    customer_id: uuid.UUID,
    channel_id: uuid.UUID,
    agent_id: uuid.UUID,
    provider: str,
    external_conversation_id: str,
) -> Conversation:
    """Cria uma conversa real de forma idempotente para o futuro webhook."""
    provider = _required_external(provider, "Provedor")
    external_conversation_id = _required_external(
        external_conversation_id, "ID externo da conversa"
    )
    customer = repository.get_customer(db, company.id, customer_id)
    channel = channel_repository.get_for_company(db, company.id, channel_id)
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if customer is None or channel is None or agent is None:
        raise NotFoundError("Cliente, canal ou Funcionário Virtual não encontrado.")
    if agent.channel_id != channel.id:
        raise DomainError("O Funcionário Virtual não pertence ao canal informado.")

    existing = repository.get_external_conversation(
        db, company.id, channel.id, provider, external_conversation_id
    )
    if existing is not None:
        return existing

    conversation = Conversation(
        company_id=company.id,
        customer_id=customer.id,
        channel_id=channel.id,
        agent_id=agent.id,
        channel_type_snapshot=str(channel.type),
        channel_name_snapshot=channel.name,
        agent_name_snapshot=agent.name,
        external_provider=provider,
        external_conversation_id=external_conversation_id,
        status=ConversationStatus.OPEN,
    )
    db.add(conversation)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = repository.get_external_conversation(
            db, company.id, channel.id, provider, external_conversation_id
        )
        if existing is None:
            raise
        return existing
    db.refresh(conversation)
    return conversation


def append_message_result(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    *,
    direction: MessageDirection,
    sender_type: MessageSenderType,
    content: str,
    delivery_status: MessageDeliveryStatus,
    external_provider: str | None = None,
    external_message_id: str | None = None,
    author: User | None = None,
    client_request_id: uuid.UUID | None = None,
    in_reply_to_message_id: uuid.UUID | None = None,
    needs_human: bool = False,
    warning_codes: list[str] | None = None,
    ai_sources: list[dict] | None = None,
    occurred_at: datetime | None = None,
    commit: bool = True,
) -> MessageAppendResult:
    """Persiste mensagem imutável e deduplica reentregas do provedor."""
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    if conversation.status == ConversationStatus.CLOSED:
        raise ConversationConflictError("A conversa está encerrada.")

    cleaned = content.strip()
    if not cleaned:
        raise DomainError("A mensagem não pode ficar vazia.")
    if len(cleaned) > get_settings().conversation_message_max_characters:
        raise DomainError("A mensagem excede o limite permitido.")
    if author is not None and author.company_id != company.id:
        raise PermissionDeniedError("O autor não pertence à empresa.")
    _validate_message_authorship(
        direction, sender_type, delivery_status, author, external_message_id
    )
    if client_request_id is not None:
        if (
            direction != MessageDirection.OUTBOUND
            or sender_type != MessageSenderType.USER
            or author is None
        ):
            raise DomainError("Identificador da requisição é exclusivo de resposta humana.")
        existing_client_message = repository.get_client_message(
            db, conversation.id, client_request_id
        )
        if existing_client_message is not None:
            if (
                existing_client_message.content != cleaned
                or existing_client_message.author_user_id != author.id
            ):
                raise ConversationConflictError(
                    "O identificador da requisição já foi usado com outra resposta."
                )
            return MessageAppendResult(existing_client_message, False)

    if in_reply_to_message_id is not None:
        if direction != MessageDirection.OUTBOUND or sender_type != MessageSenderType.AGENT:
            raise DomainError("Somente resposta automática pode referenciar uma entrada.")
        original = db.get(Message, in_reply_to_message_id)
        if original is None or original.conversation_id != conversation.id:
            raise NotFoundError("Mensagem de entrada não encontrada nesta conversa.")
        existing_reply = repository.get_automated_reply(db, conversation.id, in_reply_to_message_id)
        if existing_reply is not None:
            return MessageAppendResult(existing_reply, False)

    if external_message_id is not None:
        if external_provider is None:
            raise DomainError("Mensagem externa exige o provedor.")
        external_provider = _required_external(external_provider, "Provedor")
        external_message_id = _required_external(external_message_id, "ID da mensagem")
        existing = repository.get_external_message(
            db, conversation.id, external_provider, external_message_id
        )
        if existing is not None:
            return MessageAppendResult(existing, False)

    timestamp = occurred_at or datetime.now(UTC)
    message = Message(
        conversation_id=conversation.id,
        author_user_id=author.id if author else None,
        client_request_id=client_request_id,
        in_reply_to_message_id=in_reply_to_message_id,
        direction=direction,
        sender_type=sender_type,
        author_name_snapshot=author.name if author else None,
        content=cleaned,
        delivery_status=delivery_status,
        external_provider=external_provider,
        external_message_id=external_message_id,
        needs_human=needs_human,
        warning_codes=warning_codes or [],
        ai_sources=ai_sources,
        occurred_at=timestamp,
    )
    db.add(message)
    conversation.last_message_at = max(conversation.last_message_at, timestamp)
    if needs_human and conversation.status == ConversationStatus.OPEN:
        conversation.status = ConversationStatus.WAITING_HUMAN
        conversation.handoff_reason = "Resposta marcada para atendimento humano."
    try:
        if commit:
            db.commit()
        else:
            db.flush()
    except IntegrityError:
        db.rollback()
        if external_provider and external_message_id:
            existing = repository.get_external_message(
                db, conversation.id, external_provider, external_message_id
            )
            if existing is not None:
                return MessageAppendResult(existing, False)
        if in_reply_to_message_id is not None:
            existing_reply = repository.get_automated_reply(
                db, conversation.id, in_reply_to_message_id
            )
            if existing_reply is not None:
                return MessageAppendResult(existing_reply, False)
        if client_request_id is not None:
            existing_client_message = repository.get_client_message(
                db, conversation.id, client_request_id
            )
            if existing_client_message is not None:
                if (
                    existing_client_message.content != cleaned
                    or author is None
                    or existing_client_message.author_user_id != author.id
                ):
                    raise ConversationConflictError(
                        "O identificador da requisição já foi usado com outra resposta."
                    ) from None
                return MessageAppendResult(existing_client_message, False)
        raise
    db.refresh(message)
    return MessageAppendResult(message, True)


def append_message(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    *,
    direction: MessageDirection,
    sender_type: MessageSenderType,
    content: str,
    delivery_status: MessageDeliveryStatus,
    external_provider: str | None = None,
    external_message_id: str | None = None,
    author: User | None = None,
    client_request_id: uuid.UUID | None = None,
    in_reply_to_message_id: uuid.UUID | None = None,
    needs_human: bool = False,
    warning_codes: list[str] | None = None,
    ai_sources: list[dict] | None = None,
    occurred_at: datetime | None = None,
) -> Message:
    return append_message_result(
        db,
        company,
        conversation_id,
        direction=direction,
        sender_type=sender_type,
        content=content,
        delivery_status=delivery_status,
        external_provider=external_provider,
        external_message_id=external_message_id,
        author=author,
        client_request_id=client_request_id,
        in_reply_to_message_id=in_reply_to_message_id,
        needs_human=needs_human,
        warning_codes=warning_codes,
        ai_sources=ai_sources,
        occurred_at=occurred_at,
    ).message


def create_human_reply(
    db: Session,
    company: Company,
    user: User,
    conversation_id: uuid.UUID,
    *,
    content: str,
    client_request_id: uuid.UUID,
) -> MessageAppendResult:
    """Cria uma saída humana somente para o atendente que assumiu a conversa."""
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    if conversation.status == ConversationStatus.CLOSED:
        raise ConversationConflictError("A conversa está encerrada.")
    if (
        conversation.status != ConversationStatus.HUMAN_ACTIVE
        or conversation.assigned_user_id != user.id
    ):
        raise ConversationConflictError("Assuma esta conversa antes de enviar uma resposta humana.")
    return append_message_result(
        db,
        company,
        conversation.id,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.USER,
        content=content,
        delivery_status=MessageDeliveryStatus.PENDING,
        author=user,
        client_request_id=client_request_id,
        commit=False,
    )


def context_history(
    db: Session,
    conversation: Conversation,
    *,
    current_message_id: uuid.UUID,
    limit: int,
) -> list[dict[str, str]]:
    messages = repository.list_context_messages(
        db,
        conversation,
        exclude_message_id=current_message_id,
        limit=limit,
    )
    return [
        {"sender": str(message.sender_type), "content": message.content} for message in messages
    ]


def find_external_message(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    *,
    provider: str,
    external_message_id: str,
) -> Message | None:
    conversation = get_conversation(db, company, conversation_id)
    return repository.get_external_message(db, conversation.id, provider, external_message_id)


def find_automated_reply(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    inbound_message_id: uuid.UUID,
) -> Message | None:
    conversation = get_conversation(db, company, conversation_id)
    return repository.get_automated_reply(db, conversation.id, inbound_message_id)


def has_pending_human_offer(
    db: Session,
    company: Company,
    conversation: Conversation,
) -> bool:
    if conversation.company_id != company.id:
        raise NotFoundError("Conversa não encontrada.")
    latest = repository.get_latest_outbound_agent_message(db, conversation.id)
    return latest is not None and HUMAN_OFFER_WARNING in latest.warning_codes


def claim_ai_processing(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    *,
    lease_seconds: int,
) -> Conversation | None:
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    now = datetime.now(UTC)
    lease_expired = (
        conversation.ai_processing_started_at is None
        or conversation.ai_processing_started_at <= now - timedelta(seconds=lease_seconds)
    )
    if (
        conversation.ai_processing_message_id is not None
        and conversation.ai_processing_message_id != message_id
        and not lease_expired
    ):
        db.rollback()
        return None
    conversation.ai_processing_message_id = message_id
    conversation.ai_processing_started_at = now
    db.commit()
    db.refresh(conversation)
    return conversation


def release_ai_processing(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
) -> None:
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    if conversation.ai_processing_message_id == message_id:
        conversation.ai_processing_message_id = None
        conversation.ai_processing_started_at = None
        db.commit()
    else:
        db.rollback()


def mark_automation_completed(db: Session, message: Message, action: str) -> Message:
    current = db.get(Message, message.id, with_for_update=True)
    if current is None:
        raise NotFoundError("Mensagem não encontrada.")
    current.automation_action = action
    current.automation_completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(current)
    return current


def reopen_from_inbound(db: Session, company: Company, conversation_id: uuid.UUID) -> Conversation:
    """Nova mensagem externa reabre a mesma thread sem exigir um User."""
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    if conversation.status == ConversationStatus.CLOSED:
        conversation.status = ConversationStatus.OPEN
        conversation.closed_at = None
        conversation.assigned_user_id = None
        conversation.assigned_user_name_snapshot = None
        conversation.handoff_reason = None
        db.commit()
        db.refresh(conversation)
    return conversation


def list_customers(db: Session, company: Company) -> list[Customer]:
    return repository.list_customers(db, company.id)


def get_customer(db: Session, company: Company, customer_id: uuid.UUID) -> Customer:
    customer = repository.get_customer(db, company.id, customer_id)
    if customer is None:
        raise NotFoundError("Cliente não encontrado.")
    return customer


def list_conversations(
    db: Session,
    company: Company,
    *,
    status: ConversationStatus | None = None,
    customer_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
) -> list[Conversation]:
    return repository.list_conversations(
        db,
        company.id,
        status=status,
        customer_id=customer_id,
        channel_id=channel_id,
    )


def get_conversation(db: Session, company: Company, conversation_id: uuid.UUID) -> Conversation:
    conversation = repository.get_conversation(db, company.id, conversation_id)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    return conversation


def list_messages(
    db: Session, company: Company, conversation_id: uuid.UUID, *, limit: int
) -> list[Message]:
    conversation = get_conversation(db, company, conversation_id)
    return repository.list_messages(db, conversation.id, limit=limit)


def request_handoff(
    db: Session,
    company: Company,
    conversation_id: uuid.UUID,
    reason: str,
) -> Conversation:
    conversation = _locked_open_conversation(db, company, conversation_id)
    reason = reason.strip()
    if not reason:
        raise DomainError("O motivo não pode ficar vazio.")
    conversation.handoff_reason = reason[:2000]
    if conversation.status == ConversationStatus.OPEN:
        conversation.status = ConversationStatus.WAITING_HUMAN
    db.commit()
    db.refresh(conversation)
    return conversation


def claim(db: Session, company: Company, user: User, conversation_id: uuid.UUID) -> Conversation:
    conversation = _locked_open_conversation(db, company, conversation_id)
    if conversation.assigned_user_id is not None and conversation.assigned_user_id != user.id:
        raise ConversationConflictError("A conversa já está com outro atendente.")
    conversation.status = ConversationStatus.HUMAN_ACTIVE
    conversation.assigned_user_id = user.id
    conversation.assigned_user_name_snapshot = user.name
    db.commit()
    db.refresh(conversation)
    return conversation


def release(db: Session, company: Company, user: User, conversation_id: uuid.UUID) -> Conversation:
    conversation = _locked_open_conversation(db, company, conversation_id)
    if user.role != UserRole.OWNER and conversation.assigned_user_id != user.id:
        raise PermissionDeniedError("A conversa pertence a outro atendente.")
    conversation.status = ConversationStatus.WAITING_HUMAN
    conversation.assigned_user_id = None
    conversation.assigned_user_name_snapshot = None
    db.commit()
    db.refresh(conversation)
    return conversation


def resume_ai(
    db: Session, company: Company, user: User, conversation_id: uuid.UUID
) -> Conversation:
    """Encerra o handoff e devolve somente as próximas entradas para a automação."""
    conversation = _locked_open_conversation(db, company, conversation_id)
    if user.role != UserRole.OWNER and conversation.assigned_user_id != user.id:
        raise PermissionDeniedError("A conversa pertence a outro atendente.")
    conversation.status = ConversationStatus.OPEN
    conversation.assigned_user_id = None
    conversation.assigned_user_name_snapshot = None
    conversation.handoff_reason = None
    db.commit()
    db.refresh(conversation)
    return conversation


def close(db: Session, company: Company, user: User, conversation_id: uuid.UUID) -> Conversation:
    conversation = _locked_open_conversation(db, company, conversation_id)
    if (
        user.role != UserRole.OWNER
        and conversation.status == ConversationStatus.HUMAN_ACTIVE
        and conversation.assigned_user_id != user.id
    ):
        raise PermissionDeniedError("A conversa pertence a outro atendente.")
    conversation.status = ConversationStatus.CLOSED
    conversation.closed_at = datetime.now(UTC)
    db.commit()
    db.refresh(conversation)
    return conversation


def reopen(db: Session, company: Company, conversation_id: uuid.UUID) -> Conversation:
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    conversation.status = ConversationStatus.OPEN
    conversation.closed_at = None
    conversation.assigned_user_id = None
    conversation.assigned_user_name_snapshot = None
    conversation.handoff_reason = None
    db.commit()
    db.refresh(conversation)
    return conversation


def reset_memory(db: Session, company: Company, conversation_id: uuid.UUID) -> Conversation:
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    conversation.memory_reset_at = datetime.now(UTC)
    active_scheduling_session = scheduling_agent_sessions.get_active(
        db,
        company,
        conversation,
    )
    if active_scheduling_session is not None:
        scheduling_agent_sessions.close(
            db,
            active_scheduling_session,
            state=SchedulingAgentSessionState.ABANDONED,
        )
    else:
        db.commit()
    db.refresh(conversation)
    return conversation


def _locked_open_conversation(
    db: Session, company: Company, conversation_id: uuid.UUID
) -> Conversation:
    conversation = repository.get_conversation(db, company.id, conversation_id, for_update=True)
    if conversation is None:
        raise NotFoundError("Conversa não encontrada.")
    if conversation.status == ConversationStatus.CLOSED:
        raise ConversationConflictError("A conversa está encerrada.")
    return conversation


def _validate_message_authorship(
    direction: MessageDirection,
    sender_type: MessageSenderType,
    delivery_status: MessageDeliveryStatus,
    author: User | None,
    external_message_id: str | None,
) -> None:
    allowed_senders = {
        MessageDirection.INBOUND: {MessageSenderType.CUSTOMER},
        MessageDirection.OUTBOUND: {
            MessageSenderType.AGENT,
            MessageSenderType.USER,
        },
        MessageDirection.INTERNAL: {
            MessageSenderType.USER,
            MessageSenderType.SYSTEM,
        },
    }
    if sender_type not in allowed_senders[direction]:
        raise DomainError("Direção e autor da mensagem são incompatíveis.")
    if sender_type == MessageSenderType.USER and author is None:
        raise DomainError("Mensagem humana exige um usuário autor.")
    if sender_type != MessageSenderType.USER and author is not None:
        raise DomainError("O usuário autor só pode assinar uma mensagem humana.")
    if direction == MessageDirection.INBOUND and delivery_status != MessageDeliveryStatus.RECEIVED:
        raise DomainError("Mensagem recebida exige status received.")
    if direction == MessageDirection.INTERNAL:
        if delivery_status != MessageDeliveryStatus.NOT_APPLICABLE:
            raise DomainError("Nota interna exige status not_applicable.")
        if external_message_id is not None:
            raise DomainError("Nota interna não pode possuir ID externo.")
