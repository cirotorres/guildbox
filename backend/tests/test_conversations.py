"""Histórico operacional, deduplicação e handoff humano."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from app.companies.models import Company
from app.conversations import service
from app.conversations.models import (
    ConversationJob,
    ConversationJobType,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    MessageSenderType,
)
from app.core.database import engine
from app.core.exceptions import DomainError
from app.scheduling.models import SchedulingAgentSession, SchedulingAgentSessionStatus


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client, email: str = "owner@example.com", company: str = "Loja A"):
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert response.status_code == 201
    return response.json()


def _invite_operator(client, owner_token: str, email: str) -> str:
    assert (
        client.post(
            "/api/v1/companies/invitations",
            json={"email": email},
            headers=_auth(owner_token),
        ).status_code
        == 201
    )
    with engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invitation_token, "name": email, "password": "operatorpass"},
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def _seed_conversation(client, db_session, token: str, company_name: str = "Loja A"):
    channel_response = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram Principal"},
        headers=_auth(token),
    )
    assert channel_response.status_code == 201
    channel = channel_response.json()
    agent_response = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": "Atendente",
            "objective": "Atender clientes.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
        },
        headers=_auth(token),
    )
    assert agent_response.status_code == 201
    agent = agent_response.json()
    company = db_session.scalar(select(Company).where(Company.name == company_name))
    customer = service.upsert_external_customer(
        db_session,
        company,
        provider="zernio",
        external_customer_id="customer-ext-1",
        display_name="Maria",
    )
    conversation = service.open_external_conversation(
        db_session,
        company,
        customer_id=customer.id,
        channel_id=channel["id"],
        agent_id=agent["id"],
        provider="zernio",
        external_conversation_id="conversation-ext-1",
    )
    return company, customer, conversation, channel, agent


def test_external_ingestion_is_idempotent_and_history_is_auditable(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    company, customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, token
    )
    same_customer = service.upsert_external_customer(
        db_session,
        company,
        provider="zernio",
        external_customer_id="customer-ext-1",
        display_name="Maria Atualizada",
    )
    same_conversation = service.open_external_conversation(
        db_session,
        company,
        customer_id=customer.id,
        channel_id=conversation.channel_id,
        agent_id=conversation.agent_id,
        provider="zernio",
        external_conversation_id="conversation-ext-1",
    )
    assert same_customer.id == customer.id
    assert same_conversation.id == conversation.id

    first = service.append_message(
        db_session,
        company,
        conversation.id,
        direction=MessageDirection.INBOUND,
        sender_type=MessageSenderType.CUSTOMER,
        content="Olá, preciso de ajuda.",
        delivery_status=MessageDeliveryStatus.RECEIVED,
        external_provider="zernio",
        external_message_id="message-ext-1",
    )
    duplicate = service.append_message(
        db_session,
        company,
        conversation.id,
        direction=MessageDirection.INBOUND,
        sender_type=MessageSenderType.CUSTOMER,
        content="payload repetido",
        delivery_status=MessageDeliveryStatus.RECEIVED,
        external_provider="zernio",
        external_message_id="message-ext-1",
    )
    assert duplicate.id == first.id
    assert db_session.scalar(select(func.count()).select_from(Message)) == 1

    service.append_message(
        db_session,
        company,
        conversation.id,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.AGENT,
        content="Vou encaminhar para uma pessoa.",
        delivery_status=MessageDeliveryStatus.SENT,
        needs_human=True,
        warning_codes=["insufficient_knowledge"],
        ai_sources=[{"kind": "faq", "source_id": "safe-id"}],
    )
    messages = client.get(
        f"/api/v1/conversations/{conversation.id}/messages",
        headers=_auth(token),
    )
    assert messages.status_code == 200
    assert [item["direction"] for item in messages.json()] == ["inbound", "outbound"]
    assert messages.json()[1]["needs_human"] is True
    assert messages.json()[1]["ai_sources"][0]["kind"] == "faq"
    assert "external_message_id" not in messages.json()[0]
    fetched = client.get(f"/api/v1/conversations/{conversation.id}", headers=_auth(token)).json()
    assert fetched["status"] == "waiting_human"


def test_history_and_handoff_are_tenant_isolated(client, db_session) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    token_a = signup_a["access_token"]
    _company, customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, token_a
    )
    signup_b = _signup(client, "b@example.com", "Loja B")
    token_b = signup_b["access_token"]

    assert (
        client.get(
            f"/api/v1/conversations/customers/{customer.id}", headers=_auth(token_b)
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/conversations/{conversation.id}", headers=_auth(token_b)).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/conversations/{conversation.id}/messages", headers=_auth(token_b)
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/request-handoff",
            json={"reason": "tentativa externa"},
            headers=_auth(token_b),
        ).status_code
        == 404
    )


def test_handoff_claim_release_close_reopen_and_memory_reset(client, db_session) -> None:
    signup = _signup(client)
    owner_token = signup["access_token"]
    _company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, owner_token
    )
    operator_a = _invite_operator(client, owner_token, "operator-a@example.com")
    operator_b = _invite_operator(client, owner_token, "operator-b@example.com")

    requested = client.post(
        f"/api/v1/conversations/{conversation.id}/request-handoff",
        json={"reason": "Cliente pediu uma pessoa."},
        headers=_auth(owner_token),
    )
    assert requested.status_code == 200
    assert requested.json()["status"] == "waiting_human"

    claimed = client.post(
        f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(operator_a)
    )
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "human_active"
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(operator_b)
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/release", headers=_auth(operator_b)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/release", headers=_auth(owner_token)
        ).status_code
        == 200
    )

    resumed_by_owner = client.post(
        f"/api/v1/conversations/{conversation.id}/resume-ai",
        headers=_auth(owner_token),
    )
    assert resumed_by_owner.status_code == 200
    assert resumed_by_owner.json()["status"] == "open"
    assert resumed_by_owner.json()["handoff_reason"] is None

    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/request-handoff",
            json={"reason": "Novo handoff."},
            headers=_auth(owner_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(operator_a)
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/resume-ai",
            headers=_auth(operator_b),
        ).status_code
        == 403
    )
    resumed_by_assignee = client.post(
        f"/api/v1/conversations/{conversation.id}/resume-ai",
        headers=_auth(operator_a),
    )
    assert resumed_by_assignee.status_code == 200
    assert resumed_by_assignee.json()["status"] == "open"
    assert resumed_by_assignee.json()["assigned_user_id"] is None

    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(operator_a)
        ).status_code
        == 200
    )
    closed = client.post(
        f"/api/v1/conversations/{conversation.id}/close", headers=_auth(operator_a)
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/reopen", headers=_auth(operator_a)
        ).status_code
        == 403
    )
    reopened = client.post(
        f"/api/v1/conversations/{conversation.id}/reopen", headers=_auth(owner_token)
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/reset-memory",
            headers=_auth(operator_a),
        ).status_code
        == 403
    )
    reset = client.post(
        f"/api/v1/conversations/{conversation.id}/reset-memory",
        headers=_auth(owner_token),
    )
    assert reset.status_code == 200
    assert reset.json()["memory_reset_at"] is not None


def test_memory_reset_abandons_active_scheduling_agent_session(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    company, customer, conversation, _channel, agent = _seed_conversation(
        client, db_session, token
    )
    session = SchedulingAgentSession(
        company_id=company.id,
        conversation_id=conversation.id,
        customer_id=customer.id,
        owner_agent_id=agent["id"],
        status=SchedulingAgentSessionStatus.COLLECTING,
        memory={"service_name": "Combo corte e barba"},
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    db_session.add(session)
    db_session.commit()

    reset = client.post(
        f"/api/v1/conversations/{conversation.id}/reset-memory",
        headers=_auth(token),
    )

    assert reset.status_code == 200
    db_session.refresh(session)
    assert session.status == SchedulingAgentSessionStatus.ABANDONED


def test_assigned_user_creates_idempotent_human_reply_and_outbox_job(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, token
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(token)
        ).status_code
        == 200
    )
    request_id = str(uuid.uuid4())
    payload = {
        "content": "  Olá! Vou continuar seu atendimento.  ",
        "client_request_id": request_id,
    }

    created = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json=payload,
        headers=_auth(token),
    )
    assert created.status_code == 202
    body = created.json()
    assert body["created"] is True
    assert body["message"]["content"] == "Olá! Vou continuar seu atendimento."
    assert body["message"]["sender_type"] == "user"
    assert body["message"]["direction"] == "outbound"
    assert body["message"]["delivery_status"] == "pending"
    assert body["message"]["client_request_id"] == request_id
    assert body["job"]["job_type"] == "deliver_outbound"
    assert body["job"]["status"] == "pending"

    previews = client.get(
        "/api/v1/conversations/outbox/deliveries",
        headers=_auth(token),
    )
    assert previews.status_code == 200
    assert previews.json() == [
        {
            "job_id": body["job"]["id"],
            "conversation_id": str(conversation.id),
            "status": "pending",
            "attempts": 0,
            "max_attempts": body["job"]["max_attempts"],
            "available_at": body["job"]["available_at"],
            "completed_at": None,
            "last_error_code": None,
            "requeue_count": 0,
            "delivery_authorized_at": None,
            "message_content": "Olá! Vou continuar seu atendimento.",
            "message_delivery_status": "pending",
            "sender_type": "user",
            "author_name": "Dono",
            "customer_display_name": "Maria",
            "channel_name": "Instagram Principal",
            "created_at": body["job"]["created_at"],
        }
    ]
    assert "external" not in str(previews.json()).lower()

    replay = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json=payload,
        headers=_auth(token),
    )
    assert replay.status_code == 202
    assert replay.json()["created"] is False
    assert replay.json()["message"]["id"] == body["message"]["id"]
    assert replay.json()["job"]["id"] == body["job"]["id"]
    assert db_session.scalar(select(func.count()).select_from(Message)) == 1
    assert db_session.scalar(select(func.count()).select_from(ConversationJob)) == 1
    job = db_session.scalar(select(ConversationJob))
    assert job.job_type == ConversationJobType.DELIVER_OUTBOUND

    conflict = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={**payload, "content": "Outro conteúdo"},
        headers=_auth(token),
    )
    assert conflict.status_code == 409


def test_outbox_deliveries_support_offset_pagination(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, token
    )
    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim", headers=_auth(token)
        ).status_code
        == 200
    )
    first = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "Primeira entrega.",
            "client_request_id": str(uuid.uuid4()),
        },
        headers=_auth(token),
    )
    second = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "Segunda entrega.",
            "client_request_id": str(uuid.uuid4()),
        },
        headers=_auth(token),
    )
    assert first.status_code == 202
    assert second.status_code == 202

    first_page = client.get(
        "/api/v1/conversations/outbox/deliveries?limit=1&offset=0",
        headers=_auth(token),
    )
    second_page = client.get(
        "/api/v1/conversations/outbox/deliveries?limit=1&offset=1",
        headers=_auth(token),
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200
    assert first_page.json()[0]["message_content"] == "Segunda entrega."
    assert second_page.json()[0]["message_content"] == "Primeira entrega."

    searched = client.get(
        "/api/v1/conversations/outbox/deliveries?search=segunda",
        headers=_auth(token),
    )
    assert searched.status_code == 200
    assert [item["message_content"] for item in searched.json()] == ["Segunda entrega."]


def test_human_reply_requires_current_assignment_and_open_conversation(client, db_session) -> None:
    signup = _signup(client)
    owner_token = signup["access_token"]
    _company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, owner_token
    )
    operator_token = _invite_operator(client, owner_token, "reply-operator@example.com")
    payload = {
        "content": "Resposta humana",
        "client_request_id": str(uuid.uuid4()),
    }

    unclaimed = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json=payload,
        headers=_auth(owner_token),
    )
    assert unclaimed.status_code == 409

    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/claim",
            headers=_auth(operator_token),
        ).status_code
        == 200
    )
    other_user = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json=payload,
        headers=_auth(owner_token),
    )
    assert other_user.status_code == 409

    operator_reply = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json=payload,
        headers=_auth(operator_token),
    )
    assert operator_reply.status_code == 202

    assert (
        client.post(
            f"/api/v1/conversations/{conversation.id}/close",
            headers=_auth(operator_token),
        ).status_code
        == 200
    )
    closed = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "Depois de encerrada",
            "client_request_id": str(uuid.uuid4()),
        },
        headers=_auth(operator_token),
    )
    assert closed.status_code == 409


def test_human_reply_is_tenant_isolated(client, db_session) -> None:
    signup_a = _signup(client, "tenant-a@example.com", "Tenant A")
    _company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, signup_a["access_token"], "Tenant A"
    )
    signup_b = _signup(client, "tenant-b@example.com", "Tenant B")

    response = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "Tentativa externa",
            "client_request_id": str(uuid.uuid4()),
        },
        headers=_auth(signup_b["access_token"]),
    )
    assert response.status_code == 404


def test_deleting_channel_and_agent_preserves_historical_snapshots(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _company, _customer, conversation, channel, agent = _seed_conversation(
        client, db_session, token
    )
    assert (
        client.delete(f"/api/v1/channels/{channel['id']}", headers=_auth(token)).status_code == 204
    )

    fetched = client.get(f"/api/v1/conversations/{conversation.id}", headers=_auth(token))
    assert fetched.status_code == 200
    assert fetched.json()["channel_id"] is None
    assert fetched.json()["agent_id"] is None
    assert fetched.json()["channel_name_snapshot"] == "Instagram Principal"
    assert fetched.json()["agent_name_snapshot"] == agent["name"]


def test_invalid_message_authorship_is_rejected(client, db_session) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    company, _customer, conversation, _channel, _agent = _seed_conversation(
        client, db_session, token
    )
    with pytest.raises(DomainError, match="incompatíveis"):
        service.append_message(
            db_session,
            company,
            conversation.id,
            direction=MessageDirection.INBOUND,
            sender_type=MessageSenderType.AGENT,
            content="direção inválida",
            delivery_status=MessageDeliveryStatus.RECEIVED,
        )

    assert (
        client.get(
            "/api/v1/conversations?conversation_status=open",
            headers=_auth(token),
        ).status_code
        == 200
    )
