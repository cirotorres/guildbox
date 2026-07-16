"""Schemas Pydantic do módulo channels.

  - entrada valida o que chega da API;
  - saída define o que expomos ao cliente.

Não há segredos em Channel, mas mantemos a separação por consistência com os
demais módulos e para não acoplar o contrato da API ao modelo do banco.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.channels.models import ChannelType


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
    """Representação pública de um canal."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    type: ChannelType
    name: str
    external_account_id: str | None
    is_active: bool
    created_at: datetime
