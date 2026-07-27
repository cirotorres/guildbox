"""Entrada HTTP pública e autenticada dos webhooks Zernio."""

import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.api.deps import DbSession
from app.channels.adapters import zernio
from app.core.config import get_settings

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/zernio", status_code=status.HTTP_202_ACCEPTED)
async def receive_zernio_webhook(request: Request, db: DbSession) -> JSONResponse:
    """Autentica, normaliza e persiste antes do ACK; IA roda no worker."""
    settings = get_settings()
    secret = settings.zernio_webhook_secret.strip()
    if not secret:
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "webhook_not_configured")

    signature, signature_error = _compatible_header(
        request, "X-Zernio-Signature", "X-Late-Signature"
    )
    if signature_error:
        return _error(status.HTTP_400_BAD_REQUEST, signature_error)
    if signature is None:
        return _error(status.HTTP_401_UNAUTHORIZED, "missing_signature")
    if not _valid_hex_signature(signature):
        return _error(status.HTTP_400_BAD_REQUEST, "invalid_signature")

    raw_body, body_error = await _read_limited_body(request, settings.zernio_webhook_max_body_bytes)
    if body_error:
        return _error(status.HTTP_413_CONTENT_TOO_LARGE, body_error)
    computed = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(computed, signature):
        return _error(status.HTTP_400_BAD_REQUEST, "invalid_signature")

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error(status.HTTP_400_BAD_REQUEST, "invalid_json")
    if not isinstance(payload, dict):
        return _error(status.HTTP_400_BAD_REQUEST, "invalid_payload")

    header_event_id, event_header_error = _compatible_header(
        request, "X-Zernio-Event-Id", "X-Late-Event-Id"
    )
    if event_header_error:
        return _error(status.HTTP_400_BAD_REQUEST, event_header_error)
    payload_event_id = payload.get("id")
    if not isinstance(payload_event_id, str) or not payload_event_id.strip():
        return _error(status.HTTP_400_BAD_REQUEST, "missing_event_id")
    if header_event_id is None:
        return _error(status.HTTP_400_BAD_REQUEST, "missing_event_id_header")
    if not hmac.compare_digest(payload_event_id, header_event_id):
        return _error(status.HTTP_400_BAD_REQUEST, "event_id_mismatch")

    event_name = payload.get("event")
    if event_name == "message.received":
        parsed = zernio.parse_message_received(payload)
        accepted = zernio.accept_authenticated_inbound(db, parsed)
        if not accepted.duplicate:
            _dispatch_processing(accepted.processing_job_id)
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={"status": "accepted", "duplicate": accepted.duplicate},
        )
    if event_name in {
        "message.sent",
        "message.delivered",
        "message.read",
        "message.failed",
    }:
        parsed_delivery = zernio.parse_delivery_status(payload)
        ingested = zernio.ingest_authenticated_delivery(db, parsed_delivery)
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "status": "accepted",
                "duplicate": ingested.duplicate,
                "outcome": ingested.outcome,
            },
        )
    if event_name in {"account.connected", "account.disconnected"}:
        parsed_account = zernio.parse_account_lifecycle(payload)
        outcome = zernio.ingest_account_lifecycle(db, parsed_account)
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={"status": "accepted", "outcome": outcome},
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={"status": "ignored"},
        )


def _dispatch_processing(job_id) -> None:
    """Tenta acordar o worker; o job no PostgreSQL continua durável se falhar."""
    try:
        from app.workers.tasks import process_conversation_job

        process_conversation_job.send(str(job_id))
    except Exception:
        logger.warning("Falha ao despachar job inbound persistido %s.", job_id)


async def _read_limited_body(request: Request, max_bytes: int) -> tuple[bytes, str | None]:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared = int(content_length)
        except ValueError:
            return b"", "invalid_content_length"
        if declared < 0:
            return b"", "invalid_content_length"
        if declared > max_bytes:
            return b"", "body_too_large"

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > max_bytes:
            return b"", "body_too_large"
    return bytes(body), None


def _compatible_header(
    request: Request, primary: str, legacy: str
) -> tuple[str | None, str | None]:
    primary_value = request.headers.get(primary)
    legacy_value = request.headers.get(legacy)
    if primary_value and legacy_value and not hmac.compare_digest(primary_value, legacy_value):
        return None, "conflicting_headers"
    return primary_value or legacy_value, None


def _valid_hex_signature(value: str) -> bool:
    return len(value) == 64 and all(character in "0123456789abcdef" for character in value)


def _error(status_code: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": code})
