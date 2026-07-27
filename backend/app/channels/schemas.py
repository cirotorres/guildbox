"""Schemas Pydantic do módulo channels.

  - entrada valida o que chega da API;
  - saída define o que expomos ao cliente.

Não há segredos em Channel, mas mantemos a separação por consistência com os
demais módulos e para não acoplar o contrato da API ao modelo do banco.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.channels.models import (
    ChannelConnectionStatus,
    ChannelHealthStatus,
    ChannelType,
)


class ChannelCreate(BaseModel):
    """Dados para conectar um novo canal.

    O tipo é informado no cadastro; a validação de qual tipo é permitido no
    momento (só Instagram no MVP) e dos limites do plano acontece no service.
    """

    type: ChannelType
    name: str = Field(min_length=1, max_length=255)


class ChannelUpdate(BaseModel):
    """Alterações em um canal existente (PATCH — todos os campos opcionais).

    Cobre renomear e ativar/desativar. Só os campos presentes são aplicados.
    """

    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None


class ChannelOut(BaseModel):
    """Representação pública sem expor o identificador externo do provedor."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    type: ChannelType
    name: str
    external_account_id: str | None = Field(exclude=True)
    external_username: str | None
    connection_status: ChannelConnectionStatus
    connection_updated_at: datetime | None
    health_status: ChannelHealthStatus
    health_checked_at: datetime | None
    can_post: bool | None
    can_fetch_analytics: bool | None
    is_active: bool
    created_at: datetime

    @computed_field
    @property
    def is_linked(self) -> bool:
        return self.connection_status in {
            ChannelConnectionStatus.CONNECTED,
            ChannelConnectionStatus.NEEDS_RECONNECT,
        }


class ChannelConnectOut(BaseModel):
    """Somente a URL navegável; IDs de Profile/Account ficam no backend."""

    authorization_url: str
    connection_status: ChannelConnectionStatus


class ChannelDisconnect(BaseModel):
    confirmation: str


class ChannelConnectionHealthOut(BaseModel):
    connection_status: ChannelConnectionStatus
    health_status: ChannelHealthStatus
    checked_at: datetime
    needs_reconnect: bool
    can_post: bool | None
    can_fetch_analytics: bool | None
