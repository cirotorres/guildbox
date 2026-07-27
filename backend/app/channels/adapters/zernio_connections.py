"""Cliente HTTP restrito ao ciclo de conexão de contas Zernio."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx


class ZernioConnectionError(RuntimeError):
    """Falha normalizada; nunca propaga payload bruto ou credenciais."""

    def __init__(self, code: str, *, retryable: bool = False) -> None:
        self.code = code
        self.retryable = retryable
        super().__init__(code)


@dataclass(frozen=True)
class ZernioHealth:
    status: str
    token_valid: bool
    needs_reconnect: bool
    can_post: bool | None
    can_fetch_analytics: bool | None


class ZernioConnectionsAdapter:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ZernioConnectionError("not_configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def ensure_profile(self, *, company_id: str, company_name: str) -> str:
        profile_name = _profile_name(company_id=company_id, company_name=company_name)
        legacy_profile_name = f"guildbox-{company_id}"
        profiles = self._request("GET", "/profiles").get("profiles")
        if isinstance(profiles, list):
            for profile in profiles:
                if isinstance(profile, dict) and profile.get("name") in {
                    profile_name,
                    legacy_profile_name,
                }:
                    profile_id = profile.get("_id") or profile.get("id")
                    if isinstance(profile_id, str) and profile_id:
                        return profile_id

        payload = self._request(
            "POST",
            "/profiles",
            json={
                "name": profile_name,
                "description": f"GuildBox: {company_name}"[:255],
            },
            expected={201},
        )
        profile = payload.get("profile")
        profile_id = profile.get("_id") or profile.get("id") if isinstance(profile, dict) else None
        if not isinstance(profile_id, str) or not profile_id:
            raise ZernioConnectionError("invalid_profile_response")
        return profile_id

    def connect_url(self, *, platform: str, profile_id: str, redirect_url: str) -> str:
        payload = self._request(
            "GET",
            f"/connect/{quote(platform, safe='')}",
            params={"profileId": profile_id, "redirect_url": redirect_url},
        )
        auth_url = payload.get("authUrl")
        if not isinstance(auth_url, str) or not auth_url.startswith(("https://", "http://")):
            raise ZernioConnectionError("invalid_connect_response")
        return auth_url

    def account_health(self, account_id: str) -> ZernioHealth:
        payload = self._request("GET", f"/accounts/{quote(account_id, safe='')}/health")
        permissions = payload.get("permissions")
        if not isinstance(permissions, dict):
            permissions = {}
        status = payload.get("status")
        token = payload.get("tokenStatus")
        if status not in {"healthy", "warning", "error"} or not isinstance(token, dict):
            raise ZernioConnectionError("invalid_health_response")
        token_valid = token.get("valid") is True
        return ZernioHealth(
            status=status,
            token_valid=token_valid,
            needs_reconnect=not token_valid,
            can_post=_optional_bool(permissions.get("canPost")),
            can_fetch_analytics=_optional_bool(permissions.get("canFetchAnalytics")),
        )

    def disconnect(self, account_id: str) -> None:
        self._request(
            "DELETE",
            f"/accounts/{quote(account_id, safe='')}",
            expected={200, 204},
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        expected: frozenset[int] = frozenset({200}),
    ) -> dict[str, Any]:
        try:
            with httpx.Client(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = client.request(method, path, params=params, json=json)
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise ZernioConnectionError("temporarily_unavailable", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ZernioConnectionError("transport_error", retryable=True) from exc

        if response.status_code not in expected:
            retryable = response.status_code == 429 or response.status_code >= 500
            code = "payment_required" if response.status_code == 402 else "provider_rejected"
            raise ZernioConnectionError(code, retryable=retryable)
        if response.status_code == 204:
            return {}
        try:
            payload = response.json()
        except ValueError as exc:
            raise ZernioConnectionError("invalid_response") from exc
        if not isinstance(payload, dict):
            raise ZernioConnectionError("invalid_response")
        return payload


def _optional_bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _profile_name(*, company_id: str, company_name: str) -> str:
    """Gera um nome legível e determinístico sem usar o nome como identidade."""
    ascii_name = unicodedata.normalize("NFKD", company_name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_name).strip("-").lower()
    slug = slug or "empresa"
    # Company.name aceita até 255 caracteres; reservamos espaço para "-" + UUID.
    max_slug_length = max(1, 255 - len(company_id) - 1)
    return f"{slug[:max_slug_length].rstrip('-')}-{company_id}"
