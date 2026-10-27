"""Adapter Zernio testado somente com dados fictícios e sem rede."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.ai import engine as ai_engine
from app.channels.adapters import zernio
from app.channels.models import Channel, ChannelEvent
from app.conversations.models import Message
from tests.test_conversation_pipeline import (
    FakeChatProvider,
    _message_without_faq_match,
    _setup,
)

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_maps_message_received_webhook_to_internal_contract() -> None:
    parsed = zernio.parse_message_received(_fixture("message_received.json"))
    event = parsed.to_event(uuid.UUID("00000000-0000-0000-0000-000000000001"))

    assert parsed.account_id == "account_test_instagram_001"
    assert event.provider == "zernio"
    assert event.external_event_id == "evt_test_message_received_001"
    assert event.external_message_id == "msg_test_001"
    assert event.external_customer_id == "ig_customer_test_001"
    assert event.external_customer_username == "cliente_exemplo"
    assert event.external_conversation_id == "conv_test_001"
    assert event.content == "Olá, gostaria de saber o horário."
    assert event.occurred_at == datetime(2026, 7, 22, 23, 58, 24, 122000, tzinfo=UTC)


@pytest.mark.parametrize(
    ("event_name", "expected_status"),
    [
        ("message.sent", "sent"),
        ("message.delivered", "delivered"),
        ("message.read", "read"),
        ("message.failed", "failed"),
    ],
)
def test_maps_delivery_webhooks_to_internal_contract(event_name: str, expected_status: str) -> None:
    payload = _fixture("message_read.json")
    payload["event"] = event_name
    parsed = zernio.parse_delivery_status(payload)
    event = parsed.to_event(uuid.UUID("00000000-0000-0000-0000-000000000001"))

    assert parsed.account_id == "account_test_instagram_001"
    assert event.provider == "zernio"
    assert event.external_message_id == "external-outbound-1"
    assert event.delivery_status == expected_status
    assert event.occurred_at.tzinfo is not None


@pytest.mark.parametrize(
    ("fixture_name", "expected_message_id", "expected_name"),
    [
        ("inbox_message_recent.json", "msg_test_001", "Cliente Exemplo"),
        ("inbox_message_legacy.json", "msg_test_legacy_001", "Cliente Exemplo"),
    ],
)
def test_maps_recent_and_legacy_inbox_messages(
    fixture_name: str, expected_message_id: str, expected_name: str
) -> None:
    parsed = zernio.parse_inbox_message(_fixture("inbox_conversation.json"), _fixture(fixture_name))

    assert parsed.external_message_id == expected_message_id
    assert parsed.customer_display_name == expected_name
    assert parsed.occurred_at.tzinfo is not None


@pytest.mark.parametrize(
    "change",
    [
        {"event": "message.sent"},
        {"message.direction": "outgoing"},
        {"message.text": "   "},
        {"account.platform": "facebook"},
    ],
)
def test_rejects_unsupported_or_incomplete_webhook(change: dict[str, str]) -> None:
    payload = _fixture("message_received.json")
    path, value = next(iter(change.items()))
    target = payload
    parts = path.split(".")
    for part in parts[:-1]:
        target = target[part]  # type: ignore[index,assignment]
    target[parts[-1]] = value  # type: ignore[index]

    with pytest.raises(zernio.ZernioPayloadError):
        zernio.parse_message_received(payload)


def test_rejects_mismatched_backfill_identity() -> None:
    message = _fixture("inbox_message_recent.json")
    message["accountId"] = "another_account"

    with pytest.raises(zernio.ZernioPayloadError):
        zernio.parse_inbox_message(_fixture("inbox_conversation.json"), message)


def test_resolves_tenant_from_linked_account_and_deduplicates(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel_data, _agent = _setup(client, db_session)
    channel = db_session.get(Channel, uuid.UUID(channel_data["id"]))
    channel.external_account_id = "account_test_instagram_001"
    db_session.commit()
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    payload = _fixture("message_received.json")
    # O texto da fixture cai em `clarification_required` sem modelo; aqui o
    # objetivo é provar que a IA roda uma única vez apesar da duplicata.
    payload["message"]["text"] = _message_without_faq_match()
    parsed = zernio.parse_message_received(payload)

    first = zernio.ingest_authenticated_inbound(db_session, parsed)
    duplicate = zernio.ingest_authenticated_inbound(db_session, parsed)

    assert first.status == "processed"
    assert duplicate.duplicate is True
    assert len(provider.prompts) == 1
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 1
    assert db_session.scalar(select(func.count()).select_from(Message)) == 2
    event = db_session.get(ChannelEvent, first.event_id)
    assert event.company_id == company.id
    assert event.channel_id == channel.id


def test_rejects_unlinked_external_account(client, db_session) -> None:
    _setup(client, db_session)
    parsed = zernio.parse_message_received(_fixture("message_received.json"))

    with pytest.raises(zernio.NotFoundError, match="não está vinculada"):
        zernio.ingest_authenticated_inbound(db_session, parsed)


def test_normalized_contract_still_rejects_unknown_internal_fields() -> None:
    parsed = zernio.parse_message_received(_fixture("message_received.json"))
    event = parsed.to_event(uuid.UUID("00000000-0000-0000-0000-000000000001"))
    data = event.model_dump()
    data["company_id"] = "forged-tenant"

    with pytest.raises(ValidationError):
        type(event).model_validate(data)
