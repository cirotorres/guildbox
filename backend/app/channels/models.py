"""Modelo de Channel.

Decisões de domínio (ver docs/PRODUCT.md e docs/ARCHITECTURE.md):

  - Channel é o conceito abstrato de canal de atendimento (BR-009). Instagram
    e WhatsApp são apenas tipos; o restante do sistema nunca depende de um
    canal específico (BR-012) — a particularidade vive nos adapters/.
  - Todo Channel pertence a exatamente uma Company (BR-010). Por isso herda
    TenantMixin: a coluna company_id e seu índice vêm de graça e consistentes.
  - Cada Channel representa uma única conta externa (BR-011): um Instagram
    Business, um número de WhatsApp. external_account_id guarda essa
    referência — fica nulo enquanto a conta não foi conectada.
  - is_active cobre "ativar e desativar canal" (roadmap, Fase 1). Um canal
    nasce inativo: só passa a atender depois de conectado e ligado pelo dono.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ChannelType(StrEnum):
    """Tipos de canal reconhecidos pela plataforma.

    O enum já contempla WhatsApp porque os limites de plano (BR-013/014) o
    preveem. A CRIAÇÃO de canais WhatsApp, porém, é bloqueada no service: é
    funcionalidade da Fase 2 (roadmap). No MVP só Instagram atende.
    """

    INSTAGRAM = "instagram"
    WHATSAPP = "whatsapp"


class ChannelConnectionStatus(StrEnum):
    NOT_CONNECTED = "not_connected"
    PENDING = "pending"
    CONNECTED = "connected"
    NEEDS_RECONNECT = "needs_reconnect"
    DISCONNECTED = "disconnected"


class ChannelHealthStatus(StrEnum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    WARNING = "warning"
    ERROR = "error"


class ChannelEventType(StrEnum):
    INBOUND_MESSAGE = "inbound_message"
    DELIVERY_STATUS = "delivery_status"


class ChannelEventStatus(StrEnum):
    RECEIVED = "received"
    PROCESSED = "processed"
    PENDING_RECONCILIATION = "pending_reconciliation"
    FAILED = "failed"


class Channel(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Canal oficial de atendimento de uma empresa."""

    __tablename__ = "channels"
    __table_args__ = (
        Index(
            "uq_channels_zernio_external_account",
            "external_account_id",
            unique=True,
            postgresql_where=text("external_account_id IS NOT NULL"),
        ),
        Index(
            "uq_channels_pending_connection",
            "company_id",
            "type",
            unique=True,
            postgresql_where=text("connection_status = 'pending'"),
        ),
    )

    type: Mapped[ChannelType] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    external_account_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    connection_status: Mapped[ChannelConnectionStatus] = mapped_column(
        String(24),
        nullable=False,
        default=ChannelConnectionStatus.NOT_CONNECTED,
    )
    connection_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    health_status: Mapped[ChannelHealthStatus] = mapped_column(
        String(16), nullable=False, default=ChannelHealthStatus.UNKNOWN
    )
    health_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    can_post: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    can_fetch_analytics: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ChannelEvent(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Auditoria normalizada do gateway; o payload bruto nunca é persistido."""

    __tablename__ = "channel_events"
    __table_args__ = (
        Index(
            "uq_channel_events_provider_event",
            "company_id",
            "provider",
            "external_event_id",
            unique=True,
        ),
        Index("ix_channel_events_company_status", "company_id", "status"),
        Index("ix_channel_events_channel_occurred", "channel_id", "occurred_at"),
    )

    channel_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[ChannelEventType] = mapped_column(String(32), nullable=False)
    status: Mapped[ChannelEventStatus] = mapped_column(
        String(32), nullable=False, default=ChannelEventStatus.RECEIVED
    )
    external_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(50), nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChannelAccountEvent(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Anti-replay mínimo dos webhooks de ciclo de conta."""

    __tablename__ = "channel_account_events"
    __table_args__ = (
        Index(
            "uq_channel_account_events_provider_event",
            "provider",
            "external_event_id",
            unique=True,
        ),
    )

    channel_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
