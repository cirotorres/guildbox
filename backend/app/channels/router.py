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
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Query, status
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.channels import connections, service
from app.channels.schemas import (
    ChannelConnectionHealthOut,
    ChannelConnectOut,
    ChannelCreate,
    ChannelDisconnect,
    ChannelOut,
    ChannelUpdate,
)
from app.core.config import get_settings

router = APIRouter()


@router.get("/zernio/callback", include_in_schema=False)
def zernio_connect_callback(
    channel_id: Annotated[uuid.UUID, Query()],
) -> RedirectResponse:
    """Remove parâmetros externos do navegador e volta à tela interna."""
    frontend = get_settings().frontend_url.rstrip("/")
    target = (
        f"{frontend}/app/canais/{channel_id}?"
        + urlencode({"connection": "returned"})
    )
    return RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)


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


@router.post("/{channel_id}/connection", response_model=ChannelConnectOut)
def start_channel_connection(
    channel_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ChannelConnectOut:
    """Cria/reutiliza o Profile e devolve a URL OAuth da Zernio (Owner)."""
    channel = service.get_channel(db, company, channel_id)
    authorization_url, channel = connections.start_connect(db, company, channel)
    return ChannelConnectOut(
        authorization_url=authorization_url,
        connection_status=channel.connection_status,
    )


@router.post(
    "/{channel_id}/connection/health",
    response_model=ChannelConnectionHealthOut,
)
def refresh_channel_health(
    channel_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ChannelConnectionHealthOut:
    """Consulta a saúde na Zernio e persiste somente o estado normalizado."""
    channel = service.get_channel(db, company, channel_id)
    return connections.refresh_health(db, channel)


@router.post("/{channel_id}/connection/disconnect", response_model=ChannelOut)
def disconnect_channel(
    channel_id: uuid.UUID,
    data: ChannelDisconnect,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ChannelOut:
    """Desconecta a conta externa após confirmação explícita do Owner."""
    channel = service.get_channel(db, company, channel_id)
    return ChannelOut.model_validate(
        connections.disconnect(db, channel, data.confirmation)
    )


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
