"""Base declarativa e mixins reutilizados por todas as entidades.

Decisões vindas de docs/ARCHITECTURE.md:
  - toda entidade usa UUID como chave primária;
  - o sistema é Multi-Tenant: quase toda entidade referencia uma Company.

Os mixins evitam repetir essas colunas em cada modelo e garantem
consistência entre os módulos.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarativa única para todos os modelos do projeto."""


class UUIDPrimaryKeyMixin:
    """Chave primária UUID gerada pela aplicação."""

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )


class TimestampMixin:
    """Colunas de auditoria temporal preenchidas pelo banco."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class TenantMixin:
    """Vínculo obrigatório com a empresa dona do dado (Multi-Tenant).

    Aplicado a entidades que pertencem diretamente a uma Company. Entidades
    que herdam o tenant por relacionamento (ex.: Message via Conversation)
    não precisam repetir esta coluna.
    """

    company_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
