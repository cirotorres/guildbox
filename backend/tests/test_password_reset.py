"""Testes de segurança e ciclo de vida da recuperação de senha."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine
from app.core.email import get_email_sender
from app.core.security import hash_password_reset_token
from app.main import app

EMAIL = "owner@example.com"
OLD_PASSWORD = "supersecret"
NEW_PASSWORD = "nova-senha-segura"


class RecordingEmailSender:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def send(self, *, to: str, subject: str, html: str) -> None:
        self.messages.append({"to": to, "subject": subject, "html": html})


class FailingEmailSender:
    def send(self, *, to: str, subject: str, html: str) -> None:
        raise RuntimeError("provedor indisponível")


@pytest.fixture
def email_sender() -> RecordingEmailSender:
    sender = RecordingEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: sender
    try:
        yield sender
    finally:
        app.dependency_overrides.pop(get_email_sender, None)


def _signup(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Loja A",
            "owner_name": "Dono",
            "email": EMAIL,
            "password": OLD_PASSWORD,
        },
    )
    assert response.status_code == 201
    return response.json()


def _request_reset(client: TestClient, email: str = EMAIL):
    return client.post("/api/v1/auth/forgot-password", json={"email": email})


def _token_from_message(sender: RecordingEmailSender, index: int = -1) -> str:
    match = re.search(r"redefinir-senha\?token=([A-Za-z0-9_-]+)", sender.messages[index]["html"])
    assert match is not None
    return match.group(1)


def _login(client: TestClient, password: str):
    return client.post(
        "/api/v1/auth/login",
        data={"username": EMAIL, "password": password},
    )


def test_request_is_generic_and_does_not_store_raw_token(
    client: TestClient, email_sender: RecordingEmailSender
) -> None:
    _signup(client)
    existing = _request_reset(client)
    assert existing.status_code == 202
    assert len(email_sender.messages) == 1
    assert email_sender.messages[0]["to"] == EMAIL
    raw_token = _token_from_message(email_sender)

    with engine.begin() as connection:
        stored_hash = connection.execute(
            text("SELECT token_hash FROM password_reset_tokens")
        ).scalar_one()
    assert stored_hash == hash_password_reset_token(raw_token)
    assert stored_hash != raw_token

    unknown = _request_reset(client, "unknown@example.com")
    assert unknown.status_code == 202
    assert unknown.json() == existing.json()
    assert len(email_sender.messages) == 1


def test_reset_changes_password_consumes_token_and_revokes_old_session(
    client: TestClient, email_sender: RecordingEmailSender
) -> None:
    signup = _signup(client)
    old_access_token = signup["access_token"]
    assert _request_reset(client).status_code == 202
    raw_token = _token_from_message(email_sender)

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": NEW_PASSWORD},
    )
    assert reset.status_code == 200
    assert _login(client, OLD_PASSWORD).status_code == 401
    assert _login(client, NEW_PASSWORD).status_code == 200

    old_session = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_access_token}"},
    )
    assert old_session.status_code == 401

    reused = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "terceira-senha"},
    )
    assert reused.status_code == 400
    assert reused.json()["detail"] == "Token inválido ou expirado."


def test_new_request_invalidates_previous_link(
    client: TestClient, email_sender: RecordingEmailSender
) -> None:
    _signup(client)
    _request_reset(client)
    first_token = _token_from_message(email_sender)
    _request_reset(client)
    second_token = _token_from_message(email_sender)

    first = client.post(
        "/api/v1/auth/reset-password",
        json={"token": first_token, "new_password": NEW_PASSWORD},
    )
    assert first.status_code == 400
    second = client.post(
        "/api/v1/auth/reset-password",
        json={"token": second_token, "new_password": NEW_PASSWORD},
    )
    assert second.status_code == 200


def test_expired_and_unknown_tokens_share_safe_error(
    client: TestClient, email_sender: RecordingEmailSender
) -> None:
    _signup(client)
    _request_reset(client)
    raw_token = _token_from_message(email_sender)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE password_reset_tokens SET expires_at = :expired"),
            {"expired": datetime.now(UTC) - timedelta(minutes=1)},
        )

    expired = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": NEW_PASSWORD},
    )
    unknown = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "x" * 43, "new_password": NEW_PASSWORD},
    )
    assert expired.status_code == unknown.status_code == 400
    assert expired.json() == unknown.json() == {"detail": "Token inválido ou expirado."}


def test_password_policy_is_enforced(
    client: TestClient, email_sender: RecordingEmailSender
) -> None:
    _signup(client)
    _request_reset(client)
    raw_token = _token_from_message(email_sender)
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "curta"},
    )
    assert response.status_code == 422

    valid_after_rejection = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": NEW_PASSWORD},
    )
    assert valid_after_rejection.status_code == 200


def test_email_failure_keeps_generic_response_and_invalidates_link(
    client: TestClient,
) -> None:
    _signup(client)
    app.dependency_overrides[get_email_sender] = FailingEmailSender
    try:
        response = _request_reset(client)
    finally:
        app.dependency_overrides.pop(get_email_sender, None)

    assert response.status_code == 202
    with engine.begin() as connection:
        active_tokens = connection.execute(
            text("SELECT count(*) FROM password_reset_tokens WHERE used_at IS NULL")
        ).scalar_one()
    assert active_tokens == 0
