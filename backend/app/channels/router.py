"""Channel — conceito abstrato de canal de atendimento (BR-009..012).

Instagram e WhatsApp são apenas tipos; a lógica do sistema nunca depende de um
canal específico (a particularidade vive em adapters/). Este router expõe a
GESTÃO dos canais (conectar, listar, editar, ativar/desativar, remover). A
integração real com a conta externa (OAuth/webhooks) é um passo posterior.

Permissões:
  - leitura (listar, obter) — qualquer usuário autenticado da empresa;
  - mutação (criar, editar, remover) — apenas o Owner (BR-005/006).

Isolamento Multi-Tenant: a empresa vem sempre do token (CurrentCompany),
nunca de um parâmetro do cliente.
"""

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.channels import service
from app.channels.schemas import ChannelCreate, ChannelOut, ChannelUpdate

router = APIRouter()


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
def create_channel(
    data: ChannelCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ChannelOut:
    """Conecta um novo canal à empresa (Owner). Nasce inativo."""
    channel = service.create_channel(db, company, data)
    return ChannelOut.model_validate(channel)


@router.get("", response_model=list[ChannelOut])
def list_channels(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[ChannelOut]:
    """Lista os canais da empresa autenticada."""
    channels = service.list_channels(db, company)
    return [ChannelOut.model_validate(c) for c in channels]


@router.get("/{channel_id}", response_model=ChannelOut)
def get_channel(
    channel_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> ChannelOut:
    """Obtém um canal da empresa. 404 se não pertencer a ela."""
    channel = service.get_channel(db, company, channel_id)
    return ChannelOut.model_validate(channel)


@router.patch("/{channel_id}", response_model=ChannelOut)
def update_channel(
    channel_id: uuid.UUID,
    data: ChannelUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ChannelOut:
    """Renomeia ou ativa/desativa um canal (Owner)."""
    channel = service.update_channel(db, company, channel_id, data)
    return ChannelOut.model_validate(channel)


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(
    channel_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> None:
    """Remove um canal da empresa (Owner)."""
    service.delete_channel(db, company, channel_id)
