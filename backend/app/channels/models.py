"""Modelo de Channel.

Decisões de domínio (ver .ai/01-business-rules.md e .ai/04-database.md):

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

from enum import StrEnum

from sqlalchemy import Boolean, String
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


class Channel(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Canal oficial de atendimento de uma empresa."""

    __tablename__ = "channels"

    type: Mapped[ChannelType] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    external_account_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
