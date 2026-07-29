"""Persistência do histórico com isolamento explícito por Company."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conversations.models import Conversation, ConversationStatus, Customer, Message


def get_customer(db: Session, company_id: uuid.UUID, customer_id: uuid.UUID) -> Customer | None:
    return db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.company_id == company_id)
    )


def get_external_customer(
    db: Session, company_id: uuid.UUID, provider: str, external_id: str
) -> Customer | None:
    return db.scalar(
        select(Customer).where(
            Customer.company_id == company_id,
            Customer.external_provider == provider,
            Customer.external_customer_id == external_id,
        )
    )


def list_customers(db: Session, company_id: uuid.UUID) -> list[Customer]:
    return list(
        db.scalars(
            select(Customer)
            .where(Customer.company_id == company_id)
            .order_by(Customer.updated_at.desc())
        )
    )


def get_conversation(
    db: Session,
    company_id: uuid.UUID,
    conversation_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Conversation | None:
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_external_conversation(
    db: Session,
    company_id: uuid.UUID,
    channel_id: uuid.UUID,
    provider: str,
    external_id: str,
) -> Conversation | None:
    return db.scalar(
        select(Conversation).where(
            Conversation.company_id == company_id,
            Conversation.channel_id == channel_id,
            Conversation.external_provider == provider,
            Conversation.external_conversation_id == external_id,
        )
    )


def list_conversations(
    db: Session,
    company_id: uuid.UUID,
    *,
    status: ConversationStatus | None = None,
    customer_id: uuid.UUID | None = None,
    channel_id: uuid.UUID | None = None,
) -> list[Conversation]:
    stmt = select(Conversation).where(Conversation.company_id == company_id)
    if status is not None:
        stmt = stmt.where(Conversation.status == status)
    if customer_id is not None:
        stmt = stmt.where(Conversation.customer_id == customer_id)
    if channel_id is not None:
        stmt = stmt.where(Conversation.channel_id == channel_id)
    return list(db.scalars(stmt.order_by(Conversation.last_message_at.desc())))


def get_external_message(
    db: Session, conversation_id: uuid.UUID, provider: str, external_id: str
) -> Message | None:
    return db.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.external_provider == provider,
            Message.external_message_id == external_id,
        )
    )


def get_automated_reply(
    db: Session, conversation_id: uuid.UUID, inbound_message_id: uuid.UUID
) -> Message | None:
    return db.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.in_reply_to_message_id == inbound_message_id,
        )
    )


def get_client_message(
    db: Session, conversation_id: uuid.UUID, client_request_id: uuid.UUID
) -> Message | None:
    return db.scalar(
        select(Message).where(
            Message.conversation_id == conversation_id,
            Message.client_request_id == client_request_id,
        )
    )


def get_latest_outbound_agent_message(
    db: Session, conversation_id: uuid.UUID
) -> Message | None:
    return db.scalar(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.direction == "outbound",
            Message.sender_type == "agent",
        )
        .order_by(Message.occurred_at.desc(), Message.created_at.desc())
        .limit(1)
    )


def list_messages(db: Session, conversation_id: uuid.UUID, *, limit: int) -> list[Message]:
    newest = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.occurred_at.desc(), Message.created_at.desc())
            .limit(limit)
        )
    )
    return list(reversed(newest))


def list_context_messages(
    db: Session,
    conversation: Conversation,
    *,
    exclude_message_id: uuid.UUID,
    limit: int,
) -> list[Message]:
    stmt = (
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.id != exclude_message_id,
            Message.direction != "internal",
        )
        .order_by(Message.occurred_at.desc(), Message.created_at.desc())
        .limit(limit)
    )
    if conversation.memory_reset_at is not None:
        stmt = stmt.where(Message.occurred_at >= conversation.memory_reset_at)
    newest = list(db.scalars(stmt))
    return list(reversed(newest))
