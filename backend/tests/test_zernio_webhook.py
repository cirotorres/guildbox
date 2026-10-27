"""Fronteira HTTP do webhook Zernio: assinatura, replay e ACK durável."""

import hashlib
import hmac
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.ai import engine as ai_engine
from app.channels import webhook_router
from app.channels.models import Channel, ChannelEvent
from app.conversations import outbox
from app.conversations.models import (
    ConversationJob,
    ConversationJobStatus,
    Message,
)
from app.conversations.pipeline import process_inbound_message
from tests.test_conversation_pipeline import (
    FakeChatProvider,
    FakeDeliveryAdapter,
    _inbound,
    _message_without_faq_match,
    _setup,
)

SECRET = "test-only-webhook-secret"
FIXTURE = Path(__file__).parent / "fixtures" / "zernio" / "message_received.json"
READ_FIXTURE = Path(__file__).parent / "fixtures" / "zernio" / "message_read.json"


def _payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _read_payload() -> dict[str, object]:
    return json.loads(READ_FIXTURE.read_text(encoding="utf-8"))


def _raw(payload: dict[str, object]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()


def _headers(raw: bytes, event_id: str, *, legacy: bool = False) -> dict[str, str]:
    signature = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if legacy:
        return {
            "Content-Type": "application/json",
            "X-Late-Signature": signature,
            "X-Late-Event-Id": event_id,
        }
    return {
        "Content-Type": "application/json",
        "X-Zernio-Signature": signature,
        "X-Zernio-Event-Id": event_id,
    }


@pytest.fixture
def webhook_settings(monkeypatch):
    settings = SimpleNamespace(
        zernio_webhook_secret=SECRET,
        zernio_webhook_max_body_bytes=262_144,
    )
    monkeypatch.setattr(webhook_router, "get_settings", lambda: settings)
    return settings


def _link_channel(db_session, channel_data: dict[str, object]) -> Channel:
    channel = db_session.get(Channel, uuid.UUID(str(channel_data["id"])))
    channel.external_account_id = "account_test_instagram_001"
    db_session.commit()
    return channel


def test_accepts_signed_webhook_persists_before_worker_and_deduplicates(
    client, db_session, monkeypatch, webhook_settings
) -> None:
    _token, company, channel_data, _agent = _setup(client, db_session)
    channel = _link_channel(db_session, channel_data)
    dispatched: list[uuid.UUID] = []
    monkeypatch.setattr(
        webhook_router, "_dispatch_processing", lambda job_id: dispatched.append(job_id)
    )
    payload = _payload()
    raw = _raw(payload)
    headers = _headers(raw, str(payload["id"]))

    first = client.post("/api/v1/webhooks/zernio", content=raw, headers=headers)
    duplicate = client.post("/api/v1/webhooks/zernio", content=raw, headers=headers)

    assert first.status_code == 202
    assert first.json() == {"status": "accepted", "duplicate": False}
    assert duplicate.json() == {"status": "accepted", "duplicate": True}
    assert len(dispatched) == 1
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 1
    assert db_session.scalar(select(func.count()).select_from(Message)) == 1
    assert db_session.scalar(select(func.count()).select_from(ConversationJob)) == 1
    event = db_session.scalar(select(ChannelEvent))
    job = db_session.get(ConversationJob, dispatched[0])
    assert event.company_id == company.id
    assert event.channel_id == channel.id
    assert event.outcome == "processing_queued"
    assert job.status == ConversationJobStatus.PENDING


def test_worker_processes_persisted_message_after_ack(
    client, db_session, monkeypatch, webhook_settings
) -> None:
    _token, _company, channel_data, _agent = _setup(client, db_session)
    _link_channel(db_session, channel_data)
    dispatched: list[uuid.UUID] = []
    monkeypatch.setattr(
        webhook_router, "_dispatch_processing", lambda job_id: dispatched.append(job_id)
    )
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    payload = _payload()
    # O texto da fixture cai em `clarification_required` sem modelo; aqui o
    # objetivo é provar que o modelo só roda no worker, depois do ACK.
    payload["message"]["text"] = _message_without_faq_match()
    raw = _raw(payload)

    response = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(payload["id"])),
    )
    assert response.status_code == 202
    assert len(provider.prompts) == 0

    assert outbox.execute_job_by_id(dispatched[0]) is True
    db_session.expire_all()
    assert len(provider.prompts) == 1
    assert db_session.get(ConversationJob, dispatched[0]).status == "completed"
    assert db_session.scalar(select(func.count()).select_from(Message)) == 2


def test_accepts_delivery_events_and_ignores_status_regression(
    client, db_session, monkeypatch, webhook_settings
) -> None:
    _token, company, channel_data, _agent = _setup(client, db_session)
    _link_channel(db_session, channel_data)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    processed = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel_data["id"],
            1,
            "Qual é o horário?",
            provider="zernio",
        ),
    )
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == processed.outbound_message.id
        )
    )
    assert outbox.execute_job_by_id(job.id, adapter=FakeDeliveryAdapter()) is True
    db_session.expire_all()

    read_payload = _read_payload()
    raw = _raw(read_payload)
    first = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(read_payload["id"])),
    )
    duplicate = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(read_payload["id"])),
    )
    assert first.status_code == 202
    assert first.json() == {
        "status": "accepted",
        "duplicate": False,
        "outcome": "status_applied",
    }
    assert duplicate.json() == {
        "status": "accepted",
        "duplicate": True,
        "outcome": "status_applied",
    }
    db_session.expire_all()
    assert db_session.get(Message, processed.outbound_message.id).delivery_status == "read"

    sent_payload = _read_payload()
    sent_payload["id"] = "evt_delivery_sent_late_001"
    sent_payload["event"] = "message.sent"
    raw_sent = _raw(sent_payload)
    sent = client.post(
        "/api/v1/webhooks/zernio",
        content=raw_sent,
        headers=_headers(raw_sent, str(sent_payload["id"])),
    )
    assert sent.status_code == 202
    assert sent.json()["outcome"] == "status_ignored"
    db_session.expire_all()
    assert db_session.get(Message, processed.outbound_message.id).delivery_status == "read"


def test_rejects_reused_delivery_event_id_with_changed_status(
    client, db_session, webhook_settings
) -> None:
    _token, _company, channel_data, _agent = _setup(client, db_session)
    _link_channel(db_session, channel_data)
    payload = _read_payload()
    raw = _raw(payload)
    pending = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(payload["id"])),
    )
    assert pending.status_code == 202
    assert pending.json()["outcome"] == "message_not_found"

    payload["event"] = "message.failed"
    raw_changed = _raw(payload)
    conflict = client.post(
        "/api/v1/webhooks/zernio",
        content=raw_changed,
        headers=_headers(raw_changed, str(payload["id"])),
    )
    assert conflict.status_code == 409


@pytest.mark.parametrize(
    ("headers_factory", "expected_status", "expected_detail"),
    [
        (lambda raw, event_id: {}, 401, "missing_signature"),
        (
            lambda raw, event_id: {
                **_headers(raw, event_id),
                "X-Zernio-Signature": "0" * 64,
            },
            400,
            "invalid_signature",
        ),
        (
            lambda raw, event_id: _headers(raw, "different-event"),
            400,
            "event_id_mismatch",
        ),
    ],
)
def test_rejects_unauthenticated_or_inconsistent_delivery(
    client,
    db_session,
    webhook_settings,
    headers_factory,
    expected_status: int,
    expected_detail: str,
) -> None:
    payload = _payload()
    raw = _raw(payload)
    response = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=headers_factory(raw, str(payload["id"])),
    )

    assert response.status_code == expected_status
    assert response.json() == {"detail": expected_detail}
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 0


def test_rejects_body_over_configured_limit(client, db_session, webhook_settings) -> None:
    webhook_settings.zernio_webhook_max_body_bytes = 1_024
    payload = _payload()
    payload["padding"] = "x" * 2_000
    raw = _raw(payload)

    response = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(payload["id"])),
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "body_too_large"}
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 0


def test_accepts_legacy_headers_and_ignores_unsupported_event(
    client, db_session, webhook_settings
) -> None:
    payload = _payload()
    payload["event"] = "post.published"
    raw = _raw(payload)

    response = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(payload["id"]), legacy=True),
    )

    assert response.status_code == 202
    assert response.json() == {"status": "ignored"}
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 0


def test_account_lifecycle_links_pending_channel_and_marks_reconnect(
    client, db_session, webhook_settings
) -> None:
    _token, company, channel_data, _agent = _setup(client, db_session)
    channel = db_session.get(Channel, uuid.UUID(str(channel_data["id"])))
    company.zernio_profile_id = "profile_test_company"
    channel.connection_status = "pending"
    db_session.commit()

    connected = {
        "id": "event-account-connected-001",
        "event": "account.connected",
        "account": {
            "accountId": "account_test_instagram_lifecycle",
            "profileId": "profile_test_company",
            "platform": "instagram",
            "username": "guildbox_test",
            "displayName": "GuildBox Test",
        },
        "timestamp": "2026-07-23T18:00:00Z",
    }
    connected_raw = _raw(connected)
    response = client.post(
        "/api/v1/webhooks/zernio",
        content=connected_raw,
        headers=_headers(connected_raw, str(connected["id"])),
    )

    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "outcome": "connected"}
    db_session.refresh(channel)
    assert channel.external_account_id == "account_test_instagram_lifecycle"
    assert channel.external_username == "guildbox_test"
    assert channel.connection_status == "connected"

    duplicate = client.post(
        "/api/v1/webhooks/zernio",
        content=connected_raw,
        headers=_headers(connected_raw, str(connected["id"])),
    )
    assert duplicate.json() == {"status": "accepted", "outcome": "duplicate"}

    disconnected = {
        "id": "event-account-disconnected-001",
        "event": "account.disconnected",
        "account": {
            "accountId": "account_test_instagram_lifecycle",
            "profileId": "profile_test_company",
            "platform": "instagram",
            "username": "guildbox_test",
            "disconnectionType": "unintentional",
            "reason": "Token expired",
        },
        "timestamp": "2026-07-23T19:00:00Z",
    }
    disconnected_raw = _raw(disconnected)
    response = client.post(
        "/api/v1/webhooks/zernio",
        content=disconnected_raw,
        headers=_headers(disconnected_raw, str(disconnected["id"])),
    )

    assert response.status_code == 202
    assert response.json() == {
        "status": "accepted",
        "outcome": "needs_reconnect",
    }
    db_session.refresh(channel)
    assert channel.connection_status == "needs_reconnect"
    assert channel.is_active is False
    assert channel.health_status == "error"


def test_returns_unavailable_when_secret_is_not_configured(client, monkeypatch) -> None:
    monkeypatch.setattr(
        webhook_router,
        "get_settings",
        lambda: SimpleNamespace(zernio_webhook_secret="", zernio_webhook_max_body_bytes=262_144),
    )
    payload = _payload()
    raw = _raw(payload)

    response = client.post(
        "/api/v1/webhooks/zernio",
        content=raw,
        headers=_headers(raw, str(payload["id"])),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "webhook_not_configured"}
