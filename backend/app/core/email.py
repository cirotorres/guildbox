"""Fronteira única para envio de e-mails.

Mesma filosofia do módulo ai/provider.py: nenhum módulo de negócio fala com um
provedor de e-mail diretamente. Toda mensagem passa por um EmailSender, o que
permite trocar o provedor (ou não enviar nada, em dev/testes) sem tocar nas
regras de negócio.

Seleção automática (get_email_sender):
  - com RESEND_API_KEY definida  -> ResendEmailSender (envio real);
  - sem chave (dev/testes)       -> ConsoleEmailSender (apenas loga).

Assim o fluxo de convite funciona ponta a ponta mesmo sem infra de e-mail: o
link aparece no log. Basta preencher a chave no .env para enviar de verdade.
"""

import logging
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger("guildbox.email")

_RESEND_ENDPOINT = "https://api.resend.com/emails"
_HTTP_TIMEOUT_SECONDS = 10.0


class EmailSender(Protocol):
    """Contrato mínimo de um remetente de e-mail."""

    def send(self, *, to: str, subject: str, html: str) -> None:
        """Envia um e-mail. Deve levantar exceção se o envio falhar."""
        ...


class ConsoleEmailSender:
    """Remetente de desenvolvimento: registra o e-mail no log, sem rede.

    Usado quando não há provedor configurado. Mantém o fluxo funcional (o link
    fica visível no log) e torna os testes determinísticos e offline.
    """

    def send(self, *, to: str, subject: str, html: str) -> None:
        logger.info("[email:console] para=%s assunto=%s\n%s", to, subject, html)


class ResendEmailSender:
    """Remetente de produção via API do Resend."""

    def __init__(self, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    def send(self, *, to: str, subject: str, html: str) -> None:
        response = httpx.post(
            _RESEND_ENDPOINT,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={"from": self._sender, "to": [to], "subject": subject, "html": html},
            timeout=_HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()


@lru_cache
def get_email_sender() -> EmailSender:
    """Retorna o remetente adequado ao ambiente (cacheado por processo)."""
    settings = get_settings()
    if settings.resend_api_key:
        return ResendEmailSender(settings.resend_api_key, settings.email_from)
    return ConsoleEmailSender()
