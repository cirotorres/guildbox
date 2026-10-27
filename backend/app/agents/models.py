"""Modelo do Funcionário Virtual (Agent — BR-016..024 e BR-030..033).

Agent pertence a um Channel e mantém perto de si toda configuração de
identidade e disponibilidade. O prompt final nunca é persistido aqui: será
construído pelo AI Engine a partir destes campos (BR-022/049).
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class AgentStatus(StrEnum):
    PAUSED = "paused"
    ACTIVE = "active"


class OutsideHoursBehavior(StrEnum):
    """Comportamentos permitidos fora do horário (BR-032)."""

    PAUSE_AUTOMATICALLY = "pause_automatically"
    IGNORE_MESSAGES = "ignore_messages"
    AUTOMATIC_REPLY = "automatic_reply"


class EmojiUsage(StrEnum):
    NONE = "none"
    FEW = "few"
    MODERATE = "moderate"


class AgentChangeRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Agent(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Configuração publicada de um Funcionário Virtual."""

    __tablename__ = "agents"
    __table_args__ = (
        # BR-019: no máximo um Agent ativo por Channel, inclusive em corridas.
        Index(
            "uq_one_active_agent_per_channel",
            "channel_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    channel_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="icon-f-1", server_default="icon-f-1"
    )
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    personality: Mapped[str] = mapped_column(Text, nullable=False)
    communication_tone: Mapped[str] = mapped_column(String(255), nullable=False)
    behavior_rules: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    # Chaves são dias da semana; valores são listas de {start, end}. Vazio = 24/7.
    weekly_schedule: Mapped[dict[str, list[dict[str, str]]]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    outside_hours_behavior: Mapped[OutsideHoursBehavior] = mapped_column(
        String(32), nullable=False, default=OutsideHoursBehavior.IGNORE_MESSAGES
    )
    outside_hours_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    appointments_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    # Comportamento do Agent (0003): antes era digitado como regra da Base.
    emoji_usage: Mapped[EmojiUsage] = mapped_column(
        String(20), nullable=False, default=EmojiUsage.FEW, server_default=text("'few'")
    )
    disclosure: Mapped[str | None] = mapped_column(Text, nullable=True)
    handoff_rules: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    forbidden_topics: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    never_promise: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # Refinamento por Agent (D3): complementa ou filtra o Perfil sem alterá-lo.
    profile_extra_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_excluded_fields: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    config_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    status: Mapped[AgentStatus] = mapped_column(
        String(20), nullable=False, default=AgentStatus.PAUSED
    )


class AgentChangeRequest(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Proposta de Operator para alterar a configuração publicada de um Agent."""

    __tablename__ = "agent_change_requests"
    __table_args__ = (
        Index(
            "uq_one_pending_change_request_per_agent",
            "agent_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_agent_change_requests_company_status", "company_id", "status"),
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    requested_by_name: Mapped[str] = mapped_column(String(255), nullable=False)
    proposed_changes: Mapped[dict] = mapped_column(JSONB, nullable=False)
    base_config_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[AgentChangeRequestStatus] = mapped_column(
        String(20), nullable=False, default=AgentChangeRequestStatus.PENDING
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_by_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
