"""Contratos públicos do histórico e do fluxo de atendimento humano."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.conversations.models import (
    ConversationJobStatus,
    ConversationJobType,
    ConversationStatus,
    MessageDeliveryStatus,
    MessageDirection,
    MessageSenderType,
)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    display_name: str | None
    last_seen_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    customer_id: uuid.UUID
    channel_id: uuid.UUID | None
    agent_id: uuid.UUID | None
    assigned_user_id: uuid.UUID | None
    channel_type_snapshot: str
    channel_name_snapshot: str
    agent_name_snapshot: str
    assigned_user_name_snapshot: str | None
    status: ConversationStatus
    handoff_reason: str | None
    opened_at: datetime
    last_message_at: datetime
    closed_at: datetime | None
    memory_reset_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    author_user_id: uuid.UUID | None
    client_request_id: uuid.UUID | None
    in_reply_to_message_id: uuid.UUID | None
    direction: MessageDirection
    sender_type: MessageSenderType
    author_name_snapshot: str | None
    content: str
    content_type: str
    delivery_status: MessageDeliveryStatus
    needs_human: bool
    warning_codes: list[str]
    ai_sources: list[dict] | None
    automation_action: str | None
    automation_completed_at: datetime | None
    occurred_at: datetime
    created_at: datetime


class HumanReplyRequest(BaseModel):
    content: str = Field(min_length=1)
    client_request_id: uuid.UUID

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A mensagem não pode ficar vazia.")
        return value


class HandoffRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O motivo não pode ficar vazio.")
        return value


class DeliveryAuthorizationRequest(BaseModel):
    confirm: Literal[True]


class OutboxJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_type: ConversationJobType
    status: ConversationJobStatus
    inbound_message_id: uuid.UUID | None
    outbound_message_id: uuid.UUID | None
    attempts: int
    max_attempts: int
    available_at: datetime
    leased_until: datetime | None
    completed_at: datetime | None
    last_error_code: str | None
    requeue_count: int
    last_requeued_at: datetime | None
    last_requeued_by_user_id: uuid.UUID | None
    delivery_authorized_at: datetime | None
    delivery_authorized_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class HumanReplyOut(BaseModel):
    message: MessageOut
    job: OutboxJobOut
    created: bool


class DeliveryPreviewOut(BaseModel):
    job_id: uuid.UUID
    conversation_id: uuid.UUID
    status: ConversationJobStatus
    attempts: int
    max_attempts: int
    available_at: datetime
    completed_at: datetime | None
    last_error_code: str | None
    requeue_count: int
    delivery_authorized_at: datetime | None
    message_content: str
    message_delivery_status: MessageDeliveryStatus
    sender_type: MessageSenderType
    author_name: str | None
    customer_display_name: str | None
    channel_name: str
    created_at: datetime


class OutboxSummaryOut(BaseModel):
    delivery_mode: Literal[
        "disabled",
        "simulated",
        "zernio_manual",
        "zernio_auto",
    ]
    pending: int
    processing: int
    completed: int
    dead_letter: int
    due: int
    oldest_pending_at: datetime | None
