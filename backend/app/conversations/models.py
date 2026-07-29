"""Customer, Conversation e Message — histórico operacional e handoff."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ConversationStatus(StrEnum):
    OPEN = "open"
    WAITING_HUMAN = "waiting_human"
    HUMAN_ACTIVE = "human_active"
    CLOSED = "closed"


class MessageDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    INTERNAL = "internal"


class MessageSenderType(StrEnum):
    CUSTOMER = "customer"
    AGENT = "agent"
    USER = "user"
    SYSTEM = "system"


class MessageDeliveryStatus(StrEnum):
    RECEIVED = "received"
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    NOT_APPLICABLE = "not_applicable"


class ConversationJobType(StrEnum):
    PROCESS_INBOUND = "process_inbound"
    DELIVER_OUTBOUND = "deliver_outbound"


class ConversationJobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    DEAD_LETTER = "dead_letter"


class Customer(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Cliente final de uma Company; nunca autentica no GuildBox."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_company_updated", "company_id", "updated_at"),
        Index(
            "uq_customers_external_identity",
            "company_id",
            "external_provider",
            "external_customer_id",
            unique=True,
            postgresql_where=text("external_customer_id IS NOT NULL"),
        ),
    )

    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    external_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Conversation(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Atendimento real; Playground nunca cria registros nesta tabela."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_company_status", "company_id", "status"),
        Index("ix_conversations_company_last_message", "company_id", "last_message_at"),
        Index("ix_conversations_customer", "customer_id", "last_message_at"),
        Index("ix_conversations_assigned_user", "assigned_user_id", "status"),
        Index(
            "uq_conversations_external_identity",
            "company_id",
            "channel_id",
            "external_provider",
            "external_conversation_id",
            unique=True,
            postgresql_where=text("external_conversation_id IS NOT NULL"),
        ),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    channel_type_snapshot: Mapped[str] = mapped_column(String(20), nullable=False)
    channel_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    agent_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    assigned_user_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    external_conversation_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[ConversationStatus] = mapped_column(
        String(24), nullable=False, default=ConversationStatus.OPEN
    )
    handoff_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    memory_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_processing_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
        index=True,
    )
    ai_processing_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Message(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Mensagem imutável; o tenant é herdado e consultado via Conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_occurred", "conversation_id", "occurred_at"),
        Index(
            "uq_messages_external_identity",
            "conversation_id",
            "external_provider",
            "external_message_id",
            unique=True,
            postgresql_where=text("external_message_id IS NOT NULL"),
        ),
        Index(
            "uq_messages_automated_reply",
            "in_reply_to_message_id",
            unique=True,
            postgresql_where=text("in_reply_to_message_id IS NOT NULL"),
        ),
        Index(
            "uq_messages_client_request",
            "conversation_id",
            "client_request_id",
            unique=True,
            postgresql_where=text("client_request_id IS NOT NULL"),
        ),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    client_request_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    in_reply_to_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    direction: Mapped[MessageDirection] = mapped_column(String(16), nullable=False)
    sender_type: Mapped[MessageSenderType] = mapped_column(String(16), nullable=False)
    author_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="text", server_default="text"
    )
    external_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    external_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivery_status: Mapped[MessageDeliveryStatus] = mapped_column(String(24), nullable=False)
    needs_human: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    warning_codes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    ai_sources: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    automation_action: Mapped[str | None] = mapped_column(String(50), nullable=True)
    automation_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConversationJob(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Outbox durável para processamento e entrega, sem payload sensível duplicado."""

    __tablename__ = "conversation_jobs"
    __table_args__ = (
        Index("ix_conversation_jobs_due", "status", "available_at"),
        Index("ix_conversation_jobs_company_created", "company_id", "created_at"),
        Index(
            "uq_conversation_jobs_inbound",
            "job_type",
            "inbound_message_id",
            unique=True,
            postgresql_where=text("inbound_message_id IS NOT NULL"),
        ),
        Index(
            "uq_conversation_jobs_outbound",
            "job_type",
            "outbound_message_id",
            unique=True,
            postgresql_where=text("outbound_message_id IS NOT NULL"),
        ),
    )

    job_type: Mapped[ConversationJobType] = mapped_column(String(32), nullable=False)
    status: Mapped[ConversationJobStatus] = mapped_column(
        String(24), nullable=False, default=ConversationJobStatus.PENDING
    )
    inbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=True,
    )
    outbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=True,
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    leased_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    requeue_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    last_requeued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_requeued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    delivery_authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivery_authorized_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
