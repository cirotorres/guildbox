"""Adapter de saída Zernio: contrato HTTP e classificação segura de falhas."""

import httpx
import pytest

from app.channels.adapters.base import (
    ChannelDeliveryPermanentError,
    ChannelDeliveryRetryableError,
    ChannelDeliveryUncertainError,
    DeliveryRequest,
)
from app.channels.adapters.zernio_delivery import ZernioDeliveryAdapter


def _request() -> DeliveryRequest:
    return DeliveryRequest(
        provider="zernio",
        channel_type="instagram",
        channel_external_account_id="account_test_001",
        recipient_external_id="customer_test_001",
        conversation_external_id="conversation/test",
        content="Resposta revisada manualmente.",
        idempotency_key="local-message-001",
    )


def _adapter(handler) -> ZernioDeliveryAdapter:
    return ZernioDeliveryAdapter(
        api_key="test-key",
        base_url="https://zernio.invalid/api/v1",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def test_sends_expected_payload_and_normalizes_receipt() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.raw_path == (b"/api/v1/inbox/conversations/conversation%2Ftest/messages")
        assert request.headers["Authorization"] == "Bearer test-key"
        assert request.read() == (
            b'{"accountId":"account_test_001","message":"Resposta revisada manualmente."}'
        )
        return httpx.Response(
            200,
            json={"success": True, "data": {"messageId": "provider-message-001"}},
        )

    receipt = _adapter(handler).deliver(_request())

    assert receipt.external_message_id == "provider-message-001"


def test_rate_limit_is_retryable() -> None:
    status_code = 429
    adapter = _adapter(lambda _request: httpx.Response(status_code, json={"error": "x"}))

    with pytest.raises(ChannelDeliveryRetryableError) as exc:
        adapter.deliver(_request())

    assert exc.value.code == f"zernio_http_{status_code}"


@pytest.mark.parametrize("status_code", [408, 500, 503])
def test_timeout_and_server_responses_are_uncertain(status_code: int) -> None:
    adapter = _adapter(lambda _request: httpx.Response(status_code, json={"error": "x"}))

    with pytest.raises(ChannelDeliveryUncertainError) as exc:
        adapter.deliver(_request())

    assert exc.value.code == f"zernio_http_{status_code}_uncertain"


@pytest.mark.parametrize("status_code", [400, 401, 403, 404, 422])
def test_client_errors_are_permanent(status_code: int) -> None:
    adapter = _adapter(lambda _request: httpx.Response(status_code, json={"error": "x"}))

    with pytest.raises(ChannelDeliveryPermanentError) as exc:
        adapter.deliver(_request())

    assert exc.value.code == f"zernio_http_{status_code}"


def test_read_timeout_is_uncertain_and_must_not_retry_automatically() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("ambiguous", request=request)

    with pytest.raises(ChannelDeliveryUncertainError) as exc:
        _adapter(handler).deliver(_request())

    assert exc.value.code == "zernio_delivery_uncertain"


def test_invalid_success_receipt_is_uncertain() -> None:
    adapter = _adapter(lambda _request: httpx.Response(200, json={"success": True, "data": {}}))

    with pytest.raises(ChannelDeliveryUncertainError) as exc:
        adapter.deliver(_request())

    assert exc.value.code == "zernio_receipt_missing_id"
