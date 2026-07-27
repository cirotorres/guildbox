"""Interface comum a todos os canais.

Qualquer canal (Instagram no MVP; WhatsApp, Telegram... no futuro) implementa
este protocolo. Assim, adicionar um canal novo não altera o AI Engine nem os
demais módulos (doc 02 — arquitetura; BR-012).
"""

from dataclasses import dataclass
from typing import Protocol


class ChannelDeliveryError(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ChannelDeliveryRetryableError(ChannelDeliveryError):
    """Falha comprovadamente segura para retry."""


class ChannelDeliveryPermanentError(ChannelDeliveryError):
    """Falha que exige correção ou intervenção."""


class ChannelDeliveryUncertainError(ChannelDeliveryError):
    """Pode ter sido enviada; nunca repetir automaticamente."""


class InboundMessage(Protocol):
    """Mensagem recebida de um canal, já normalizada."""

    external_customer_id: str
    text: str


class ChannelAdapter(Protocol):
    """Contrato mínimo de um canal: enviar e normalizar mensagens."""

    def send_message(self, external_customer_id: str, text: str) -> None:
        """Envia uma resposta ao cliente pelo canal."""
        ...

    def parse_inbound(self, payload: dict) -> InboundMessage:
        """Converte o payload bruto do canal em uma mensagem normalizada."""
        ...


@dataclass(frozen=True)
class DeliveryRequest:
    """Dados mínimos em memória para uma entrega; não são duplicados no outbox."""

    provider: str
    channel_type: str
    channel_external_account_id: str | None
    recipient_external_id: str
    conversation_external_id: str
    content: str
    idempotency_key: str


@dataclass(frozen=True)
class DeliveryReceipt:
    external_message_id: str


class ChannelDeliveryAdapter(Protocol):
    """Fronteira server-side usada pelo outbox para enviar uma resposta."""

    def deliver(self, request: DeliveryRequest) -> DeliveryReceipt:
        """Entrega uma mensagem usando `idempotency_key` quando o provedor permitir."""
        ...
