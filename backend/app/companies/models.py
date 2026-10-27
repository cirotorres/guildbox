"""Modelos de Company e User.

Decisões de domínio (ver docs/PRODUCT.md e docs/ARCHITECTURE.md):

  - Company é a raiz do tenant: centraliza plano, canais, conhecimento e
    clientes. Ela NÃO possui credenciais — não tem email nem senha.
  - User é quem autentica. Email e senha vivem aqui. Todo User pertence a
    exatamente uma Company (BR-001) via company_id.
  - O acesso ao sistema é sempre feito por um User; a Company é resolvida a
    partir de user.company_id. Ninguém "loga como empresa".
  - Cada Company tem exatamente um Owner (BR-002). Essa unicidade é garantida
    no banco por um índice único parcial (role = 'owner'), não apenas em código.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.billing.plans import Plan
from app.shared.models.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class UserRole(StrEnum):
    """Papéis iniciais (BR-005/006). Owner tem acesso irrestrito; Operator
    possui permissões limitadas."""

    OWNER = "owner"
    OPERATOR = "operator"


class Company(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Empresa que utiliza o GuildBox — a fronteira do tenant.

    Não herda TenantMixin: ela é a própria raiz, não referencia outra empresa.
    """

    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    plan: Mapped[Plan] = mapped_column(String(20), nullable=False, default=Plan.BASIC)
    # Um Profile Zernio representa a Company no MVP e nunca é exposto na API.
    zernio_profile_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    users: Mapped[list["User"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Pessoa que acessa o sistema. Detentora das credenciais de autenticação.

    Não herda TenantMixin porque precisa de configuração específica no
    company_id (o índice parcial de Owner). A coluna é equivalente à do mixin.
    """

    __tablename__ = "users"
    __table_args__ = (
        # BR-002: no máximo um Owner por empresa. Garantido pelo banco.
        Index(
            "uq_one_owner_per_company",
            "company_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    auth_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    role: Mapped[UserRole] = mapped_column(String(20), nullable=False)

    company: Mapped["Company"] = relationship(back_populates="users")


class InvitationStatus(StrEnum):
    """Ciclo de vida de um convite de operador.

    PENDING: aguardando o convidado aceitar. ACCEPTED: já virou usuário.
    REVOKED: cancelado pelo Owner antes do aceite.
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"


class Invitation(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Convite para um colaborador entrar como Operator (BR-003).

    O onboarding de um Operator tem ciclo de vida próprio (enviado, aceito,
    revogado, expira) — por isso é uma entidade, não um detalhe técnico. O Owner
    informa o e-mail; o convidado recebe o link com o `token` e se cadastra,
    definindo a própria senha, com a role fixa em operator.

    Herda TenantMixin: todo convite pertence à empresa que o emitiu.
    """

    __tablename__ = "invitations"
    __table_args__ = (
        # No máximo um convite PENDENTE por e-mail dentro da mesma empresa.
        # Garantido no banco (mesma técnica do Owner único). Convites já aceitos
        # ou revogados não bloqueiam um novo convite futuro.
        Index(
            "uq_one_pending_invitation_per_email",
            "company_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[InvitationStatus] = mapped_column(
        String(20), nullable=False, default=InvitationStatus.PENDING
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CompanyProfile(Base, TimestampMixin):
    """Fatos institucionais da Company, compartilhados por todos os Agents (0003).

    Fica fora das Bases de Conhecimento: o Perfil é da Company. Ajustes de um
    Agent específico vivem no próprio Agent, nunca aqui.
    """

    __tablename__ = "company_profiles"

    company_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        primary_key=True,
    )
    public_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    segment: Mapped[str | None] = mapped_column(String(120), nullable=True)
    short_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    main_offers: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    differentiators: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    not_served: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_point: Mapped[str | None] = mapped_column(String(200), nullable=True)
    service_hours: Mapped[str | None] = mapped_column(Text, nullable=True)
    holidays: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_methods: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    parking_or_access: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_contacts: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    content_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
