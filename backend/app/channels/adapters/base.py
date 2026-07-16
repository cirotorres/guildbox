"""Interface comum a todos os canais.

Qualquer canal (Instagram no MVP; WhatsApp, Telegram... no futuro) implementa
este protocolo. Assim, adicionar um canal novo não altera o AI Engine nem os
demais módulos (doc 02 — arquitetura; BR-012).
"""

from typing import Protocol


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
