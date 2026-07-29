"""Normalização offline dos payloads de Inbox da Zernio.

Esta camada não faz HTTP e não conhece credenciais. Payloads de webhook só
devem chegar aqui depois da futura validação de assinatura/anti-replay.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.channels import gateway, repository
from app.channels.gateway import (
    DeliveryStatusChannelEvent,
    GatewayIngestionResult,
    InboundAcceptanceResult,
    InboundChannelEvent,
)
from app.channels.models import Channel, ChannelAccountEvent, ChannelType
from app.companies.models import Company
from app.core.exceptions import DomainError, NotFoundError


class ZernioPayloadError(DomainError):
    """Payload autêntico, mas incompatível com o contrato suportado."""


class ZernioAccountConflictError(DomainError):
    status_code = 409


class _ZernioModel(BaseModel):
    # O fornecedor pode acrescentar campos sem quebrar nossa ingestão. Campos
    # essenciais continuam tipados e obrigatórios nos modelos abaixo.
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class _WebhookSender(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    name: str | None = Field(default=None, max_length=255)
    username: str | None = Field(default=None, max_length=255)


class _WebhookMessage(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    conversation_id: str = Field(alias="conversationId", min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)
    platform_message_id: str = Field(alias="platformMessageId", min_length=1, max_length=255)
    direction: Literal["incoming"]
    text: str | None
    attachments: list[dict[str, object]]
    sender: _WebhookSender
    sent_at: datetime = Field(alias="sentAt")
    is_read: bool = Field(alias="isRead")


class _WebhookOutboundMessage(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)
    direction: Literal["outgoing"]
    sent_at: datetime | None = Field(default=None, alias="sentAt")


class _WebhookAccount(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)


class _MessageReceivedWebhook(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    event: Literal["message.received"]
    message: _WebhookMessage
    account: _WebhookAccount
    timestamp: datetime


class _MessageSentWebhook(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    event: Literal["message.sent"]
    message: _WebhookOutboundMessage
    account: _WebhookAccount
    timestamp: datetime


class _MessageStatusWebhook(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    event: Literal["message.delivered", "message.read", "message.failed"]
    message: _WebhookOutboundMessage
    account: _WebhookAccount
    status_at: datetime = Field(alias="statusAt")
    timestamp: datetime


class _AccountLifecycle(_ZernioModel):
    account_id: str = Field(alias="accountId", min_length=1, max_length=255)
    profile_id: str = Field(alias="profileId", min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)
    username: str = Field(min_length=1, max_length=255)
    display_name: str | None = Field(default=None, alias="displayName", max_length=255)
    disconnection_type: str | None = Field(default=None, alias="disconnectionType", max_length=30)
    reason: str | None = Field(default=None, max_length=500)


class _AccountLifecycleWebhook(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    event: Literal["account.connected", "account.disconnected"]
    account: _AccountLifecycle
    timestamp: datetime


class _InboxConversation(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)
    account_id: str = Field(alias="accountId", min_length=1, max_length=255)
    participant_id: str = Field(alias="participantId", min_length=1, max_length=255)
    participant_name: str | None = Field(default=None, alias="participantName", max_length=255)


class _InboxMessage(_ZernioModel):
    id: str = Field(min_length=1, max_length=255)
    conversation_id: str = Field(alias="conversationId", min_length=1, max_length=255)
    account_id: str = Field(alias="accountId", min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=30)
    message: str | None = None
    sender_id: str = Field(alias="senderId", min_length=1, max_length=255)
    sender_name: str | None = Field(default=None, alias="senderName", max_length=255)
    direction: Literal["incoming"]
    created_at: datetime = Field(alias="createdAt")
    # Registros históricos observados podem não carregar estes campos.
    attachments: list[dict[str, object]] = Field(default_factory=list)


@dataclass(frozen=True)
class ParsedZernioInbound:
    """Identidade externa validada antes da resolução segura do tenant."""

    account_id: str
    platform: str
    external_event_id: str
    external_message_id: str
    external_customer_id: str
    external_customer_username: str | None
    external_conversation_id: str
    content: str
    customer_display_name: str | None
    occurred_at: datetime

    def to_event(self, channel_id: uuid.UUID) -> InboundChannelEvent:
        return InboundChannelEvent(
            event_type="inbound_message",
            provider="zernio",
            external_event_id=self.external_event_id,
            channel_id=channel_id,
            external_message_id=self.external_message_id,
            external_customer_id=self.external_customer_id,
            external_customer_username=self.external_customer_username,
            external_conversation_id=self.external_conversation_id,
            content=self.content,
            customer_display_name=self.customer_display_name,
            occurred_at=self.occurred_at,
        )


@dataclass(frozen=True)
class ParsedZernioDelivery:
    account_id: str
    platform: str
    external_event_id: str
    external_message_id: str
    delivery_status: Literal["sent", "delivered", "read", "failed"]
    occurred_at: datetime

    def to_event(self, channel_id: uuid.UUID) -> DeliveryStatusChannelEvent:
        return DeliveryStatusChannelEvent(
            event_type="delivery_status",
            provider="zernio",
            external_event_id=self.external_event_id,
            channel_id=channel_id,
            external_message_id=self.external_message_id,
            delivery_status=self.delivery_status,
            occurred_at=self.occurred_at,
        )


@dataclass(frozen=True)
class ParsedZernioAccountLifecycle:
    external_event_id: str
    event: Literal["account.connected", "account.disconnected"]
    account_id: str
    profile_id: str
    platform: str
    username: str
    disconnection_type: Literal["intentional", "unintentional"] | None
    occurred_at: datetime


def parse_message_received(payload: dict[str, object]) -> ParsedZernioInbound:
    """Converte um `message.received` já autenticado, sem tocar no banco."""
    try:
        source = _MessageReceivedWebhook.model_validate(payload)
        _validate_platform(source.account.platform, source.message.platform)
        content = _required_text(source.message.text)
    except (ValidationError, ValueError) as exc:
        raise ZernioPayloadError("Payload message.received inválido ou não suportado.") from exc
    return ParsedZernioInbound(
        account_id=source.account.id,
        platform=source.account.platform,
        external_event_id=source.id,
        # O ID interno é compartilhado entre webhook e consulta da Inbox.
        external_message_id=source.message.id,
        external_customer_id=source.message.sender.id,
        external_customer_username=source.message.sender.username,
        external_conversation_id=source.message.conversation_id,
        content=content,
        customer_display_name=source.message.sender.name or source.message.sender.username,
        occurred_at=source.message.sent_at,
    )


def parse_delivery_status(payload: dict[str, object]) -> ParsedZernioDelivery:
    """Normaliza eventos de saída sem persistir detalhes de erro do provedor."""
    try:
        event_name = payload.get("event")
        if event_name == "message.sent":
            source = _MessageSentWebhook.model_validate(payload)
            status: Literal["sent", "delivered", "read", "failed"] = "sent"
            occurred_at = source.message.sent_at or source.timestamp
        else:
            source = _MessageStatusWebhook.model_validate(payload)
            if source.event == "message.delivered":
                status = "delivered"
            elif source.event == "message.read":
                status = "read"
            else:
                status = "failed"
            occurred_at = source.status_at
        _validate_platform(source.account.platform, source.message.platform)
    except (ValidationError, ValueError) as exc:
        raise ZernioPayloadError("Payload de status de entrega inválido ou não suportado.") from exc
    return ParsedZernioDelivery(
        account_id=source.account.id,
        platform=source.account.platform,
        external_event_id=source.id,
        external_message_id=source.message.id,
        delivery_status=status,
        occurred_at=occurred_at,
    )


def parse_account_lifecycle(
    payload: dict[str, object],
) -> ParsedZernioAccountLifecycle:
    """Normaliza vínculo/desvínculo sem guardar o motivo bruto do provedor."""
    try:
        source = _AccountLifecycleWebhook.model_validate(payload)
        _channel_type(source.account.platform)
        if source.event == "account.disconnected" and (
            source.account.disconnection_type not in {"intentional", "unintentional"}
            or not source.account.reason
        ):
            raise ValueError("Tipo de desconexão inválido.")
    except (ValidationError, ValueError) as exc:
        raise ZernioPayloadError("Payload de ciclo de conta inválido ou não suportado.") from exc
    return ParsedZernioAccountLifecycle(
        external_event_id=source.id,
        event=source.event,
        account_id=source.account.account_id,
        profile_id=source.account.profile_id,
        platform=source.account.platform,
        username=source.account.username,
        disconnection_type=source.account.disconnection_type,
        occurred_at=source.timestamp,
    )


def ingest_account_lifecycle(db: Session, parsed: ParsedZernioAccountLifecycle) -> str:
    """Aplica o evento de forma idempotente usando somente vínculos internos."""
    from app.companies.repository import get_company_by_zernio_profile

    company = get_company_by_zernio_profile(db, parsed.profile_id)
    if company is None:
        return "profile_unmatched"
    if repository.get_account_event(db, "zernio", parsed.external_event_id):
        return "duplicate"
    channel_type = _channel_type(parsed.platform)
    linked = repository.get_by_external_account(db, parsed.account_id, channel_type)

    if parsed.event == "account.disconnected":
        if linked is None or linked.company_id != company.id:
            return _record_account_outcome(
                db,
                company.id,
                None,
                parsed,
                "account_unmatched",
            )
        intentional = parsed.disconnection_type == "intentional"
        linked.connection_status = "disconnected" if intentional else "needs_reconnect"
        linked.connection_updated_at = parsed.occurred_at
        linked.health_status = "unknown" if intentional else "error"
        linked.health_checked_at = parsed.occurred_at
        linked.can_post = None if intentional else False
        linked.can_fetch_analytics = None if intentional else False
        linked.is_active = False
        if intentional:
            linked.external_account_id = None
        repository.save(db, linked)
        return _record_account_outcome(
            db,
            company.id,
            linked.id,
            parsed,
            "disconnected" if intentional else "needs_reconnect",
        )

    if linked is not None:
        if linked.company_id != company.id:
            return _record_account_outcome(
                db,
                company.id,
                None,
                parsed,
                "account_conflict",
            )
        channel = linked
    else:
        pending = repository.list_pending_by_type(db, company.id, channel_type)
        if len(pending) != 1:
            return _record_account_outcome(
                db,
                company.id,
                None,
                parsed,
                "connection_unmatched",
            )
        channel = pending[0]

    channel.external_account_id = parsed.account_id
    channel.external_username = parsed.username
    channel.connection_status = "connected"
    channel.connection_updated_at = parsed.occurred_at
    channel.health_status = "unknown"
    channel.health_checked_at = None
    channel.can_post = None
    channel.can_fetch_analytics = None
    repository.save(db, channel)
    return _record_account_outcome(db, company.id, channel.id, parsed, "connected")


def _record_account_outcome(
    db: Session,
    company_id: uuid.UUID,
    channel_id: uuid.UUID | None,
    parsed: ParsedZernioAccountLifecycle,
    outcome: str,
) -> str:
    repository.save_account_event(
        db,
        ChannelAccountEvent(
            company_id=company_id,
            channel_id=channel_id,
            provider="zernio",
            external_event_id=parsed.external_event_id,
            event_type=parsed.event,
            outcome=outcome,
            occurred_at=parsed.occurred_at,
        ),
    )
    return outcome


def parse_inbox_message(
    conversation_payload: dict[str, object], message_payload: dict[str, object]
) -> ParsedZernioInbound:
    """Converte uma mensagem obtida por backfill/read-only da Inbox."""
    try:
        conversation = _InboxConversation.model_validate(conversation_payload)
        message = _InboxMessage.model_validate(message_payload)
        _validate_inbox_identity(conversation, message)
        content = _required_text(message.message)
    except (ValidationError, ValueError) as exc:
        raise ZernioPayloadError("Payload de backfill da Inbox inválido ou não suportado.") from exc
    return ParsedZernioInbound(
        account_id=conversation.account_id,
        platform=conversation.platform,
        external_event_id=f"inbox-backfill:{message.id}",
        external_message_id=message.id,
        external_customer_id=message.sender_id,
        external_customer_username=None,
        external_conversation_id=conversation.id,
        content=content,
        customer_display_name=message.sender_name or conversation.participant_name,
        occurred_at=message.created_at,
    )


def ingest_authenticated_inbound(
    db: Session, parsed: ParsedZernioInbound
) -> GatewayIngestionResult:
    """Resolve Company pelo accountId persistido e entrega ao gateway interno."""
    company, channel = resolve_linked_account(db, parsed)
    return gateway.ingest_event(db, company, parsed.to_event(channel.id))


def accept_authenticated_inbound(
    db: Session, parsed: ParsedZernioInbound
) -> InboundAcceptanceResult:
    """Persiste uma entrega autenticada e enfileira IA, sem processá-la."""
    company, channel = resolve_linked_account(db, parsed)
    return gateway.accept_inbound_event(db, company, parsed.to_event(channel.id))


def ingest_authenticated_delivery(
    db: Session, parsed: ParsedZernioDelivery
) -> GatewayIngestionResult:
    """Resolve o tenant pelo accountId e aplica uma transição monotônica."""
    company, channel = resolve_linked_account(db, parsed)
    return gateway.ingest_event(db, company, parsed.to_event(channel.id))


def resolve_linked_account(
    db: Session, parsed: ParsedZernioInbound | ParsedZernioDelivery
) -> tuple[Company, Channel]:
    """Resolve o tenant somente pelo vínculo server-side do accountId."""
    channel_type = _channel_type(parsed.platform)
    channels = repository.list_active_by_external_account(db, parsed.account_id, channel_type)
    if not channels:
        raise NotFoundError("Conta externa não está vinculada a um canal ativo.")
    if len(channels) > 1:
        raise ZernioAccountConflictError("Conta externa está vinculada a mais de um canal ativo.")
    channel = channels[0]
    company = db.get(Company, channel.company_id)
    if company is None:
        raise NotFoundError("Empresa do canal externo não foi encontrada.")
    return company, channel


def _required_text(value: str | None) -> str:
    if value is None or not value.strip():
        raise ValueError("Mensagens sem texto ainda não são suportadas pelo pipeline.")
    return value.strip()


def _channel_type(platform: str) -> ChannelType:
    if platform != "instagram":
        raise ZernioPayloadError("Plataforma Zernio ainda não suportada.")
    return ChannelType.INSTAGRAM


def _validate_platform(account_platform: str, message_platform: str) -> None:
    if account_platform != message_platform:
        raise ValueError("Plataformas da conta e mensagem divergem.")
    _channel_type(account_platform)


def _validate_inbox_identity(conversation: _InboxConversation, message: _InboxMessage) -> None:
    if conversation.id != message.conversation_id:
        raise ValueError("Mensagem não pertence à conversa informada.")
    if conversation.account_id != message.account_id:
        raise ValueError("Mensagem não pertence à conta informada.")
    _validate_platform(conversation.platform, message.platform)
