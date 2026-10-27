"""Auditoria técnica das chamadas de IA, sem conteúdo de clientes."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class AIUsageOrigin(StrEnum):
    PLAYGROUND = "playground"
    CONVERSATION = "conversation"
    ROUTER = "router"


class AIUsageStatus(StrEnum):
    STARTED = "started"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AIUsageRecord(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Uma tentativa real de chat; prompts e respostas não são persistidos aqui."""

    __tablename__ = "ai_usage_records"
    __table_args__ = (
        Index("ix_ai_usage_company_created", "company_id", "created_at"),
        Index("ix_ai_usage_company_status", "company_id", "status"),
        Index("ix_ai_usage_conversation", "conversation_id", "created_at"),
    )

    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    inbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    outbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    origin: Mapped[AIUsageOrigin] = mapped_column(String(24), nullable=False)
    status: Mapped[AIUsageStatus] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    measured_duration_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    provider_total_duration_ns: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    provider_load_duration_ns: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    provider_prompt_duration_ns: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    provider_generation_duration_ns: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    failure_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Tamanho total das mensagens enviadas e fontes do turno (spec 0005).
    prompt_characters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Permanecem nulos até existir uma política comercial versionada.
    provider_cost_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 8), nullable=True
    )
    provider_cost_currency: Mapped[str | None] = mapped_column(
        String(3), nullable=True
    )
    credits_charged: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    pricing_policy_version: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
