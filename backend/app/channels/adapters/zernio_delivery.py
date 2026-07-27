"""Adapter HTTP de saída Zernio usado pelos modos manual e automático."""

from urllib.parse import quote

import httpx

from app.channels.adapters.base import (
    ChannelDeliveryPermanentError,
    ChannelDeliveryRetryableError,
    ChannelDeliveryUncertainError,
    DeliveryReceipt,
    DeliveryRequest,
)


class ZernioDeliveryAdapter:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("ZERNIO_API_KEY não configurada")
        if not base_url.strip():
            raise ValueError("ZERNIO_BASE_URL não configurada")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def deliver(self, request: DeliveryRequest) -> DeliveryReceipt:
        """Envia texto; timeout ambíguo não é considerado seguro para retry."""
        _validate_request(request)
        conversation_id = quote(request.conversation_external_id, safe="")
        try:
            with httpx.Client(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = client.post(
                    f"/inbox/conversations/{conversation_id}/messages",
                    json={
                        "accountId": request.channel_external_account_id,
                        "message": request.content,
                    },
                )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ChannelDeliveryRetryableError("zernio_connect_failed") from exc
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.RemoteProtocolError) as exc:
            raise ChannelDeliveryUncertainError("zernio_delivery_uncertain") from exc
        except httpx.HTTPError as exc:
            raise ChannelDeliveryUncertainError("zernio_transport_uncertain") from exc

        if response.status_code == 429:
            raise ChannelDeliveryRetryableError(f"zernio_http_{response.status_code}")
        if response.status_code == 408 or response.status_code >= 500:
            raise ChannelDeliveryUncertainError(f"zernio_http_{response.status_code}_uncertain")
        if response.status_code < 200 or response.status_code >= 300:
            raise ChannelDeliveryPermanentError(f"zernio_http_{response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ChannelDeliveryUncertainError("zernio_receipt_invalid") from exc
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise ChannelDeliveryUncertainError("zernio_receipt_invalid")
        data = payload.get("data")
        message_id = data.get("messageId") if isinstance(data, dict) else None
        if not isinstance(message_id, str) or not message_id.strip():
            raise ChannelDeliveryUncertainError("zernio_receipt_missing_id")
        if len(message_id.strip()) > 255:
            raise ChannelDeliveryUncertainError("zernio_receipt_invalid_id")
        return DeliveryReceipt(external_message_id=message_id.strip())


def _validate_request(request: DeliveryRequest) -> None:
    if request.provider != "zernio":
        raise ChannelDeliveryPermanentError("provider_mismatch")
    if request.channel_type != "instagram":
        raise ChannelDeliveryPermanentError("channel_type_unsupported")
    required = (
        request.channel_external_account_id,
        request.conversation_external_id,
        request.content.strip(),
    )
    if any(not value for value in required):
        raise ChannelDeliveryPermanentError("delivery_request_incomplete")
