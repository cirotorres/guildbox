"""Modelos operacionais de agendamento.

Serviços continuam pertencendo ao catálogo estruturado de Knowledge. Este
módulo acrescenta somente o que é operacional: quem executa, quando pode
executar e a reserva confirmada.
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class AppointmentStatus(StrEnum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class AppointmentSource(StrEnum):
    AGENT = "agent"
    MANUAL = "manual"


class AppointmentDraftStatus(StrEnum):
    COLLECTING = "collecting"
    AWAITING_SLOT = "awaiting_slot"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    HANDOFF = "handoff"


class SchedulingAgentSessionStatus(StrEnum):
    COLLECTING = "collecting"
    OFFERING_SLOTS = "offering_slots"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ABANDONED = "abandoned"
    NEEDS_HUMAN = "needs_human"


class Professional(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Profissional humano que pode executar serviços de uma Company."""

    __tablename__ = "scheduling_professionals"
    __table_args__ = (
        Index(
            "uq_scheduling_professional_name_company_ci",
            "company_id",
            text("lower(name)"),
            unique=True,
        ),
        Index(
            "ix_scheduling_professionals_company_active",
            "company_id",
            "active",
        ),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="America/Fortaleza"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    external_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ProfessionalService(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Habilita um profissional para um Serviço estruturado."""

    __tablename__ = "scheduling_professional_services"
    __table_args__ = (
        UniqueConstraint(
            "professional_id",
            "service_id",
            name="uq_scheduling_professional_service",
        ),
        CheckConstraint(
            "duration_override_minutes IS NULL OR duration_override_minutes > 0",
            name="ck_scheduling_professional_service_duration",
        ),
        Index(
            "ix_scheduling_professional_services_company_service",
            "company_id",
            "service_id",
        ),
    )

    professional_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scheduling_professionals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("service_details.knowledge_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    duration_override_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AvailabilityRule(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Janela semanal recorrente, expressa no fuso do profissional."""

    __tablename__ = "scheduling_availability_rules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_scheduling_rule_weekday"),
        CheckConstraint("start_time < end_time", name="ck_scheduling_rule_time_order"),
        UniqueConstraint(
            "professional_id",
            "weekday",
            "start_time",
            "end_time",
            name="uq_scheduling_availability_rule",
        ),
        Index(
            "ix_scheduling_rules_professional_weekday",
            "professional_id",
            "weekday",
        ),
    )

    professional_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scheduling_professionals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class AvailabilityBlock(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Exceção temporal: folga, reunião, feriado ou bloqueio manual."""

    __tablename__ = "scheduling_availability_blocks"
    __table_args__ = (
        CheckConstraint(
            "starts_at < ends_at",
            name="ck_scheduling_block_time_order",
        ),
        Index(
            "ix_scheduling_blocks_professional_period",
            "professional_id",
            "starts_at",
            "ends_at",
        ),
    )

    professional_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scheduling_professionals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class Appointment(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Reserva confirmada; preço, nomes e duração são preservados em snapshots."""

    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint(
            "starts_at < ends_at",
            name="ck_appointments_time_order",
        ),
        Index("ix_appointments_company_start", "company_id", "starts_at"),
        Index("ix_appointments_customer", "customer_id", "starts_at"),
        Index(
            "uq_appointments_company_idempotency",
            "company_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        ExcludeConstraint(
            ("professional_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), "[)"), "&&"),
            where=text("status = 'confirmed'"),
            using="gist",
            name="ex_appointments_professional_overlap",
        ),
    )

    professional_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scheduling_professionals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmation_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        String(24),
        nullable=False,
        default=AppointmentStatus.CONFIRMED,
        server_default=AppointmentStatus.CONFIRMED.value,
    )
    source: Mapped[AppointmentSource] = mapped_column(String(16), nullable=False)
    customer_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_contact_snapshot: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    professional_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancellation_reason: Mapped[str | None] = mapped_column(
        String(1000), nullable=True
    )


class AppointmentItem(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Serviço de um Appointment; o MVP conversa sobre um item, o schema aceita N."""

    __tablename__ = "appointment_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_appointment_items_quantity"),
        CheckConstraint(
            "duration_minutes > 0",
            name="ck_appointment_items_duration",
        ),
        CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="ck_appointment_items_price",
        ),
        UniqueConstraint(
            "appointment_id",
            "position",
            name="uq_appointment_items_position",
        ),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("appointments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("service_details.knowledge_id", ondelete="SET NULL"),
        nullable=True,
    )
    service_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BRL")
    position: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class AppointmentDraft(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Estado explícito da coleta conversacional, sem depender da memória do LLM."""

    __tablename__ = "appointment_drafts"
    __table_args__ = (
        Index(
            "uq_appointment_drafts_active_conversation",
            "conversation_id",
            unique=True,
            postgresql_where=text(
                "status IN ('collecting', 'awaiting_slot', 'awaiting_confirmation')"
            ),
        ),
        Index("ix_appointment_drafts_company_status", "company_id", "status"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[AppointmentDraftStatus] = mapped_column(
        String(32),
        nullable=False,
        default=AppointmentDraftStatus.COLLECTING,
        server_default=AppointmentDraftStatus.COLLECTING.value,
    )
    collected_data: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    last_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("appointments.id", ondelete="SET NULL"),
        nullable=True,
    )


class SchedulingAgentSession(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Sessão da V2 que marca o controle temporário pelo agente especialista."""

    __tablename__ = "scheduling_agent_sessions"
    __table_args__ = (
        Index(
            "uq_scheduling_agent_sessions_active_conversation",
            "conversation_id",
            unique=True,
            postgresql_where=text(
                "status IN ('collecting', 'offering_slots', 'awaiting_confirmation')"
            ),
        ),
        Index("ix_scheduling_agent_sessions_company_status", "company_id", "status"),
        Index("ix_scheduling_agent_sessions_owner_agent", "owner_agent_id"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[SchedulingAgentSessionStatus] = mapped_column(
        String(32),
        nullable=False,
        default=SchedulingAgentSessionStatus.COLLECTING,
        server_default=SchedulingAgentSessionStatus.COLLECTING.value,
    )
    memory: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    last_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("appointments.id", ondelete="SET NULL"),
        nullable=True,
    )
