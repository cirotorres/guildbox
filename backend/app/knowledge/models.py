"""Bases de Conhecimento compartilháveis da Company (BR-025..029/045..048)."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pgvector.sqlalchemy import Vector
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models.base import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class KnowledgeBaseStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class KnowledgeKind(StrEnum):
    POLICY = "policy"
    FAQ = "faq"
    PRODUCT = "product"
    SERVICE = "service"


class PolicyCategory(StrEnum):
    CANCELLATION = "cancellation"
    RESCHEDULING = "rescheduling"
    EXCHANGE_RETURN = "exchange_return"
    WARRANTY = "warranty"
    DELAY = "delay"
    PAYMENT = "payment"
    OTHER = "other"


class StructuredSourceKind(StrEnum):
    """Tipo de fonte do índice estruturado; o Perfil não é linha de `knowledge`."""

    FAQ = "faq"
    POLICY = "policy"
    PRODUCT = "product"
    SERVICE = "service"
    COMPANY_PROFILE = "company_profile"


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


class KnowledgeOnboardingTemplateStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class KnowledgeOnboardingRunStatus(StrEnum):
    DRAFT = "draft"
    READY_TO_PUBLISH = "ready_to_publish"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class KnowledgeOnboardingPublicationTargetKind(StrEnum):
    POLICY = "policy"
    AGENT_BEHAVIOR = "agent_behavior"
    FAQ = "faq"
    PRODUCT = "product"
    SERVICE = "service"


class KnowledgeOnboardingPublicationAction(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    SKIPPED = "skipped"
    ARCHIVED = "archived"


class StructuredKnowledgeIndexStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class KnowledgeBase(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Coleção de conhecimento que poderá ser usada por vários Agents."""

    __tablename__ = "knowledge_bases"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    structured_index_status: Mapped[StructuredKnowledgeIndexStatus] = mapped_column(
        String(20),
        nullable=False,
        default=StructuredKnowledgeIndexStatus.PENDING,
        server_default=text("'pending'"),
    )
    structured_index_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    structured_indexed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    structured_index_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Marcas da fila de reindexação, usadas pela recuperação de órfãos (E4).
    structured_index_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    structured_index_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[KnowledgeBaseStatus] = mapped_column(
        String(20), nullable=False, default=KnowledgeBaseStatus.ACTIVE
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    __table_args__ = (
        Index(
            "uq_knowledge_bases_company_name_ci",
            "company_id",
            func.lower(name),
            unique=True,
        ),
        Index(
            "uq_knowledge_bases_primary_per_company",
            "company_id",
            unique=True,
            postgresql_where=text("is_primary"),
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
        # Consulta estruturada do catálogo por trigram (spec 0006).
        Index(
            "ix_knowledge_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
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


class CustomerPolicy(Base):
    """Política dizível ao cliente (cancelamento, troca, atraso...), fonte de resposta."""

    __tablename__ = "customer_policies"

    knowledge_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="CASCADE"),
        primary_key=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[PolicyCategory] = mapped_column(String(32), nullable=False)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default=text("100")
    )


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
        Index(
            "ix_catalog_items_category_trgm",
            "category",
            postgresql_using="gin",
            postgresql_ops={"category": "gin_trgm_ops"},
        ),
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


class StructuredKnowledgeEmbedding(Base, TenantMixin, TimestampMixin):
    """Embedding semântico de uma fonte estruturada de Knowledge.

    Diferente de `DocumentChunk`, este índice representa itens já normalizados
    em tabelas próprias (Políticas, FAQ, Produtos e Serviços) e o Perfil da
    Empresa, que não é linha de `knowledge` e por isso tem `knowledge_id` nulo.
    """

    __tablename__ = "structured_knowledge_embeddings"
    __table_args__ = (
        Index(
            "ix_structured_knowledge_embeddings_company_base",
            "company_id",
            "knowledge_base_id",
        ),
        Index(
            "ix_structured_knowledge_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    knowledge_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[StructuredSourceKind] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(255), nullable=False)
    embedding_dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class KnowledgeOnboardingTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Questionário versionado usado para preencher uma base pelo onboarding."""

    __tablename__ = "knowledge_onboarding_templates"
    __table_args__ = (
        Index(
            "uq_knowledge_onboarding_templates_code_version",
            "code",
            "version",
            unique=True,
        ),
    )

    code: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    schema: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[KnowledgeOnboardingTemplateStatus] = mapped_column(
        String(20),
        nullable=False,
        default=KnowledgeOnboardingTemplateStatus.ACTIVE,
    )


class KnowledgeOnboardingRun(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Execução do onboarding de uma Company antes de publicar em Knowledge."""

    __tablename__ = "knowledge_onboarding_runs"
    __table_args__ = (
        Index(
            "ix_knowledge_onboarding_runs_company_base_status",
            "company_id",
            "knowledge_base_id",
            "status",
        ),
        Index(
            "ix_knowledge_onboarding_runs_template",
            "template_code",
            "template_version",
        ),
        # Um rascunho por Company (spec 0004): a UI trata "o rascunho".
        Index(
            "uq_onboarding_runs_one_draft_per_company",
            "company_id",
            unique=True,
            postgresql_where=text("status IN ('draft', 'ready_to_publish')"),
        ),
    )

    # Nulo nos runs da Company (0004); runs antigos guardam a Base de origem.
    knowledge_base_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    published_base_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"),
        nullable=True,
    )
    agent_behavior_applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_onboarding_templates.id", ondelete="SET NULL"),
        nullable=True,
    )
    template_code: Mapped[str] = mapped_column(String(100), nullable=False)
    template_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[KnowledgeOnboardingRunStatus] = mapped_column(
        String(32),
        nullable=False,
        default=KnowledgeOnboardingRunStatus.DRAFT,
    )
    answers: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    generated_preview: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    completion_score: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class KnowledgeOnboardingPublication(
    Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin
):
    """Rastro do que uma execução de onboarding criou ou atualizou."""

    __tablename__ = "knowledge_onboarding_publications"
    __table_args__ = (
        Index(
            "ix_knowledge_onboarding_publications_run",
            "company_id",
            "run_id",
        ),
        Index(
            "ix_knowledge_onboarding_publications_source",
            "company_id",
            "knowledge_base_id",
            "source_code",
            "target_kind",
        ),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_onboarding_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_code: Mapped[str] = mapped_column(String(160), nullable=False)
    target_kind: Mapped[KnowledgeOnboardingPublicationTargetKind] = mapped_column(
        String(32), nullable=False
    )
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("knowledge.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[KnowledgeOnboardingPublicationAction] = mapped_column(
        String(20), nullable=False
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
