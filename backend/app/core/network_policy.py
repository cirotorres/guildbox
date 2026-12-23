"""Política de destinos de rede configurados pelo operador (spec 0010).

Fonte única para decidir se um endpoint é loopback, se uma URL é aceitável e
se uma credencial pode acompanhar um destino. Não resolve DNS: a decisão usa
apenas o texto configurado, de modo previsível e testável.
"""

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

# Hosts que sabidamente exigem credencial; sem chave a configuração está errada.
KNOWN_AUTHENTICATED_HOSTS = ("ollama.com", "api.openai.com")


def is_loopback_host(host: str | None) -> bool:
    """`localhost`, 127.0.0.0/8 e ::1. Nomes como `ollama` não são loopback."""
    if not host:
        return False
    normalized = host.strip().strip("[]").lower().rstrip(".")
    if normalized == "localhost" or normalized.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _is_known_authenticated(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == known or host.endswith(f".{known}") for known in KNOWN_AUTHENTICATED_HOSTS)


@dataclass(frozen=True)
class Endpoint:
    """Destino HTTP validado e a credencial que pode acompanhá-lo."""

    base_url: str
    host: str
    api_key: str | None
    is_loopback: bool

    def __repr__(self) -> str:  # nunca expõe a credencial
        return f"Endpoint(base_url={self.base_url!r}, authenticated={self.api_key is not None})"

    @property
    def origin(self) -> str:
        return normalize_base_url(self.base_url)


def normalize_base_url(url: str) -> str:
    return url.strip().rstrip("/")


def same_endpoint(first: str, second: str) -> bool:
    return canonical_endpoint(first) == canonical_endpoint(second)


def canonical_endpoint(url: str) -> str:
    """Normalize scheme/authority, never a case-sensitive API path."""
    parts = urlsplit(normalize_base_url(url))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path,
                       parts.query, parts.fragment))


def resolve_endpoint(
    base_url: str,
    api_key: str | None,
    *,
    setting_name: str,
    key_setting_name: str,
    offline: bool = False,
) -> Endpoint:
    """Valida destino e credencial.

    - esquema http/https, host presente, sem usuário/senha, query ou fragmento;
    - loopback nunca recebe chave (evita mandar a chave Cloud ao localhost);
    - host sabidamente autenticado exige chave;
    - sem chave, nenhum header Authorization é enviado;
    - no perfil offline, somente loopback.
    As mensagens citam apenas nomes de variáveis, nunca valores.
    """
    raw = (base_url or "").strip()
    if not raw:
        raise ValueError(f"{setting_name} não configurada")
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"}:
        raise ValueError(f"{setting_name} deve usar http ou https")
    if not parts.hostname:
        raise ValueError(f"{setting_name} não informa um host válido")
    if parts.username is not None or parts.password is not None:
        raise ValueError(f"{setting_name} não pode conter credenciais na URL")
    if parts.query or parts.fragment:
        raise ValueError(f"{setting_name} não pode conter query string ou fragmento")
    try:
        parts.port  # noqa: B018 - valida a porta
    except ValueError as exc:
        raise ValueError(f"{setting_name} possui porta inválida") from exc

    host = parts.hostname
    loopback = is_loopback_host(host)
    key = (api_key or "").strip() or None
    if offline and not loopback:
        raise ValueError(
            f"{setting_name} aponta para destino externo; o perfil offline aceita só loopback"
        )
    if loopback and key is not None:
        raise ValueError(
            f"{key_setting_name} definida para um endpoint local ({setting_name}); "
            "o Ollama/servidor local não recebe credencial"
        )
    if key is not None and parts.scheme != "https":
        raise ValueError(f"{setting_name} deve usar https quando há credencial")
    if key is None and _is_known_authenticated(host):
        raise ValueError(f"{key_setting_name} não configurada para {setting_name}")
    return Endpoint(
        base_url=normalize_base_url(raw), host=host, api_key=key, is_loopback=loopback
    )


def offline_violations_for_url(url: str, setting_name: str) -> list[str]:
    """Usado pela validação do perfil offline das Settings (sem credenciais na mensagem)."""
    parts = urlsplit((url or "").strip())
    if not parts.hostname or not is_loopback_host(parts.hostname):
        return [setting_name]
    return []
