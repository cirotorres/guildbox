"""Ciclo Profile/connect/health/disconnect sem chamadas externas."""

import json
from urllib.parse import parse_qs

import httpx

from app.channels.adapters.zernio_connections import (
    ZernioConnectionsAdapter,
)


def _adapter(handler) -> ZernioConnectionsAdapter:
    return ZernioConnectionsAdapter(
        api_key="test-key",
        base_url="https://zernio.invalid/api/v1",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def test_reuses_profile_and_builds_connect_url() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/profiles"):
            return httpx.Response(
                200,
                json={
                    "profiles": [
                        {
                            "_id": "profile-existing",
                            "name": "empresa-company-001",
                        }
                    ]
                },
            )
        assert request.url.path.endswith("/connect/instagram")
        query = parse_qs(request.url.query.decode())
        assert query["profileId"] == ["profile-existing"]
        assert query["redirect_url"] == ["https://api.test/callback?channel_id=1"]
        return httpx.Response(200, json={"authUrl": "https://zernio.test/oauth"})

    adapter = _adapter(handler)
    profile_id = adapter.ensure_profile(
        company_id="company-001",
        company_name="Empresa",
    )
    url = adapter.connect_url(
        platform="instagram",
        profile_id=profile_id,
        redirect_url="https://api.test/callback?channel_id=1",
    )

    assert profile_id == "profile-existing"
    assert url == "https://zernio.test/oauth"
    assert all(request.headers["Authorization"] == "Bearer test-key" for request in requests)


def test_creates_profile_and_normalizes_health_and_disconnect() -> None:
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET" and request.url.path.endswith("/profiles"):
            return httpx.Response(200, json={"profiles": []})
        if request.method == "POST":
            body = json.loads(request.read())
            assert body["name"] == "empresa-2-company-002"
            assert body["description"] == "GuildBox: Empresa 2"
            return httpx.Response(201, json={"profile": {"_id": "profile-new"}})
        if request.method == "DELETE":
            return httpx.Response(200, json={"message": "Disconnected"})
        return httpx.Response(
            200,
            json={
                "status": "warning",
                "tokenStatus": {"valid": False},
                "permissions": {
                    "canPost": False,
                    "canFetchAnalytics": True,
                },
            },
        )

    adapter = _adapter(handler)
    assert (
        adapter.ensure_profile(
            company_id="company-002",
            company_name="Empresa 2",
        )
        == "profile-new"
    )
    health = adapter.account_health("account/002")
    adapter.disconnect("account/002")

    assert health.status == "warning"
    assert health.needs_reconnect is True
    assert health.can_post is False
    assert health.can_fetch_analytics is True
    assert methods == ["GET", "POST", "GET", "DELETE"]


def test_reuses_legacy_profile_name() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(
            200,
            json={
                "profiles": [
                    {
                        "_id": "profile-legacy",
                        "name": "guildbox-company-003",
                    }
                ]
            },
        )

    assert (
        _adapter(handler).ensure_profile(
            company_id="company-003",
            company_name="Empresa antiga",
        )
        == "profile-legacy"
    )


def test_profile_name_is_readable_normalized_and_bounded() -> None:
    captured_name = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_name
        if request.method == "GET":
            return httpx.Response(200, json={"profiles": []})
        captured_name = json.loads(request.read())["name"]
        return httpx.Response(201, json={"profile": {"_id": "profile-new"}})

    _adapter(handler).ensure_profile(
        company_id="27e4bab8-3661-4624-bed8-a963a7cc0c32",
        company_name=("  Clínica São José & Filhos  " * 20),
    )

    assert captured_name.startswith("clinica-sao-jose-filhos-")
    assert captured_name.endswith("27e4bab8-3661-4624-bed8-a963a7cc0c32")
    assert len(captured_name) <= 255
