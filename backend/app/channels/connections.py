"""Orquestração segura do ciclo Profile/OAuth/saúde da Zernio."""

from datetime import UTC, datetime
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.channels import repository
from app.channels.adapters.zernio_connections import (
    ZernioConnectionError,
    ZernioConnectionsAdapter,
)
from app.channels.models import (
    Channel,
    ChannelConnectionStatus,
    ChannelHealthStatus,
    ChannelType,
)
from app.channels.schemas import ChannelConnectionHealthOut
from app.companies.models import Company
from app.companies.repository import save_company
from app.core.config import get_settings
from app.core.exceptions import DomainError


class ZernioUnavailableError(DomainError):
    status_code = 503


def _adapter() -> ZernioConnectionsAdapter:
    settings = get_settings()
    return ZernioConnectionsAdapter(
        api_key=settings.zernio_api_key,
        base_url=settings.zernio_base_url,
        timeout_seconds=settings.zernio_timeout_seconds,
    )


def start_connect(db: Session, company: Company, channel: Channel) -> tuple[str, Channel]:
    if channel.type != ChannelType.INSTAGRAM:
        raise DomainError("Este tipo de canal ainda não pode ser conectado.")
    competing = [
        item
        for item in repository.list_pending_by_type(db, company.id, channel.type)
        if item.id != channel.id
    ]
    if competing:
        raise DomainError("Já existe uma conexão Instagram em andamento nesta empresa.")
    settings = get_settings()
    callback_base = settings.zernio_connect_callback_url.strip()
    if not callback_base:
        raise ZernioUnavailableError(
            "O callback público da conexão Zernio ainda não foi configurado."
        )
    adapter = _adapter()
    try:
        # Não confie cegamente no ID persistido: o Profile pode ter sido
        # removido no dashboard ou pertencer a uma API key anterior.
        profile_id = adapter.ensure_profile(
            company_id=str(company.id),
            company_name=company.name,
        )
        if company.zernio_profile_id != profile_id:
            company.zernio_profile_id = profile_id
            save_company(db, company)
        separator = "&" if "?" in callback_base else "?"
        redirect_url = f"{callback_base}{separator}" + urlencode({"channel_id": str(channel.id)})
        authorization_url = adapter.connect_url(
            platform=ChannelType(channel.type).value,
            profile_id=profile_id,
            redirect_url=redirect_url,
        )
    except ZernioConnectionError as exc:
        raise _public_error(exc) from exc

    channel.connection_status = ChannelConnectionStatus.PENDING
    channel.connection_updated_at = datetime.now(UTC)
    return authorization_url, repository.save(db, channel)


def refresh_health(db: Session, channel: Channel) -> ChannelConnectionHealthOut:
    if not channel.external_account_id:
        raise DomainError("Este canal ainda não possui uma conta conectada.")
    try:
        result = _adapter().account_health(channel.external_account_id)
    except ZernioConnectionError as exc:
        raise _public_error(exc) from exc

    now = datetime.now(UTC)
    channel.health_status = ChannelHealthStatus(result.status)
    channel.health_checked_at = now
    channel.can_post = result.can_post
    channel.can_fetch_analytics = result.can_fetch_analytics
    if result.needs_reconnect:
        channel.connection_status = ChannelConnectionStatus.NEEDS_RECONNECT
        channel.is_active = False
        channel.connection_updated_at = now
    elif channel.connection_status != ChannelConnectionStatus.CONNECTED:
        channel.connection_status = ChannelConnectionStatus.CONNECTED
        channel.connection_updated_at = now
    repository.save(db, channel)
    return ChannelConnectionHealthOut(
        connection_status=channel.connection_status,
        health_status=channel.health_status,
        checked_at=now,
        needs_reconnect=result.needs_reconnect,
        can_post=channel.can_post,
        can_fetch_analytics=channel.can_fetch_analytics,
    )


def disconnect(db: Session, channel: Channel, confirmation: str) -> Channel:
    if confirmation != "DESCONECTAR":
        raise DomainError('Digite "DESCONECTAR" para confirmar.')
    if not channel.external_account_id:
        raise DomainError("Este canal não possui uma conta externa conectada.")
    try:
        _adapter().disconnect(channel.external_account_id)
    except ZernioConnectionError as exc:
        raise _public_error(exc) from exc

    now = datetime.now(UTC)
    channel.connection_status = ChannelConnectionStatus.DISCONNECTED
    channel.connection_updated_at = now
    channel.health_status = ChannelHealthStatus.UNKNOWN
    channel.health_checked_at = None
    channel.can_post = None
    channel.can_fetch_analytics = None
    channel.is_active = False
    channel.external_account_id = None
    return repository.save(db, channel)


def _public_error(exc: ZernioConnectionError) -> DomainError:
    if exc.code == "not_configured":
        return ZernioUnavailableError("A integração Zernio não está configurada.")
    if exc.code == "payment_required":
        return DomainError("A Zernio exige configuração de cobrança para esta conexão.")
    if exc.retryable:
        return ZernioUnavailableError(
            "A Zernio está temporariamente indisponível. Tente novamente."
        )
    return DomainError("A Zernio recusou a operação de conexão.")
