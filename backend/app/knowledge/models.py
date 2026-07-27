"""Bases de Conhecimento compartilháveis da Company (BR-025..029/045..048)."""

import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class KnowledgeBaseStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class KnowledgeKind(StrEnum):
    COMPANY_RULE = "company_rule"
    FAQ = "faq"
    PRODUCT = "product"
    SERVICE = "service"


class KnowledgeStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class PriceMode(StrEnum):
    FIXED = "fixed"
    STARTING_AT = "starting_at"
    ON_REQUEST = "on_request"


class AvailabilityStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    ON_REQUEST = "on_request"


class KnowledgeBase(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Coleção de conhecimento que poderá ser usada por vários Agents."""

    __tablename__ = "knowledge_bases"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    status: Mapped[KnowledgeBaseStatus] = mapped_column(
        String(20), nullable=False, default=KnowledgeBaseStatus.ACTIVE
    )
    __table_args__ = (
        Index(
            "uq_knowledge_bases_company_name_ci",
            "company_id",
            func.lower(name),
            unique=True,
        ),
    )


class Knowledge(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Fonte tipada pertencente a exatamente uma KnowledgeBase."""

    __tablename__ = "knowledge"
    __table_args__ = (
        Index(
            "ix_knowledge_company_base_kind_status",
            "company_id",
            "knowledge_base_id",
            "kind",
            "status",
        ),
        Index(
            "uq_catalog_item_name_per_base_kind_ci",
            "company_id",
            "knowledge_base_id",
            "kind",
            text("lower(name)"),
            unique=True,
            postgresql_where=text(
                "kind IN ('product', 'service') AND name IS NOT NULL"
            ),
        ),
    )

    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    kind: Mapped[KnowledgeKind] = mapped_column(String(32), nullable=False)
    status: Mapped[KnowledgeStatus] = mapped_column(
        String(20), nullable=False, default=KnowledgeStatus.ACTIVE
    )


class CompanyRule(Base):
    """Regra aplicada diretamente às instruções, sem busca vetorial (BR-029)."""

    __tablename__ = "company_rules"

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="CASCADE"),
        primary_key=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)


class FrequentlyAskedQuestion(Base):
    """Pergunta e resposta mantidas como conteúdo estruturado."""

    __tablename__ = "frequently_asked_questions"

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="CASCADE"),
        primary_key=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)


class CatalogItem(Base):
    """Campos comuns de Produtos e Serviços, consultáveis sem RAG."""

    __tablename__ = "catalog_items"
    __table_args__ = (
        CheckConstraint(
            "(price_mode = 'on_request' AND price_amount IS NULL) OR "
            "(price_mode IN ('fixed', 'starting_at') AND price_amount IS NOT NULL "
            "AND price_amount >= 0)",
            name="ck_catalog_price_mode_amount",
        ),
        CheckConstraint("char_length(currency) = 3", name="ck_catalog_currency_length"),
    )

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="CASCADE"),
        primary_key=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    price_mode: Mapped[PriceMode] = mapped_column(String(20), nullable=False)
    price_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="BRL")
    availability: Mapped[AvailabilityStatus] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProductDetails(Base):
    __tablename__ = "product_details"

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_items.knowledge_id", ondelete="CASCADE"),
        primary_key=True,
    )
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)


class ServiceDetails(Base):
    __tablename__ = "service_details"
    __table_args__ = (
        CheckConstraint(
            "duration_minutes IS NULL OR duration_minutes > 0",
            name="ck_service_positive_duration",
        ),
    )

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_items.knowledge_id", ondelete="CASCADE"),
        primary_key=True,
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requires_scheduling: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )


# Detalhe técnico do relacionamento muitos-para-muitos (BR-046).
agent_knowledge_bases = Table(
    "agent_knowledge_bases",
    Base.metadata,
    Column(
        "agent_id",
        PG_UUID(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "knowledge_base_id",
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "company_id",
        PG_UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    ),
)
