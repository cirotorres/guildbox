"""Pipeline interno: histórico, disponibilidade, IA e handoff sem Zernio."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.agents.models import Agent
from app.ai import engine as ai_engine
from app.ai import retrieval
from app.ai.models import AIUsageRecord
from app.ai.provider import AICompletion, AICompletionUsage
from app.ai.schemas import AIEngineResult
from app.channels import gateway
from app.channels.adapters.base import (
    ChannelDeliveryUncertainError,
    DeliveryReceipt,
    DeliveryRequest,
)
from app.channels.models import Channel, ChannelEvent
from app.companies.models import Company, Invitation
from app.conversations import outbox, service
from app.conversations.models import (
    ConversationJob,
    ConversationJobStatus,
    ConversationJobType,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    MessageSenderType,
)
from app.conversations.pipeline import (
    NormalizedInboundMessage,
    ProcessingAction,
    process_inbound_message,
)
from app.knowledge.models import KnowledgeBase
from app.scheduling import extractor as appointment_extractor
from app.scheduling.models import Appointment, AppointmentDraft


class FakeChatProvider:
    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.calls: list[list] = []

    def chat(self, messages, *, response_format=None) -> AICompletion:
        self.calls.append(list(messages))
        self.prompts.append("\n\n".join(message.content for message in messages))
        return AICompletion(
            content="Atendemos de segunda a sexta, das 8h às 18h.",
            provider="fake",
            model="fake-chat",
            usage=AICompletionUsage(input_tokens=20, output_tokens=10, total_tokens=30),
        )


class FakeDeliveryAdapter:
    def __init__(self) -> None:
        self.requests = []

    def deliver(self, request):
        self.requests.append(request)
        return DeliveryReceipt(external_message_id="external-outbound-1")


class FailingDeliveryAdapter:
    def deliver(self, _request):
        raise outbox.RetryableJobError("provider_timeout")


class UncertainDeliveryAdapter:
    def deliver(self, _request):
        raise ChannelDeliveryUncertainError("zernio_delivery_uncertain")


FIXTURES = Path(__file__).parent / "fixtures" / "channel_events"

FAQ_DIRECT_MESSAGE = "Qual é o horário de atendimento?"
# Casam a FAQ de `_setup` só lexicalmente, abaixo de 0,70, e por isso chegam
# ao modelo com a FAQ como evidência.
_MESSAGES_WITHOUT_FAQ_MATCH = (
    "Vocês abrem na sexta-feira?",
    "Até que horas vocês ficam abertos na sexta?",
)


def _message_without_faq_match(variant: int = 0) -> str:
    """Pergunta geral que chega ao modelo.

    "Qual é o horário?" cai em `clarification_required` e
    `FAQ_DIRECT_MESSAGE` é respondida pela FAQ sem modelo; nenhuma das duas
    serve para provar que o modelo foi chamado.
    """
    return _MESSAGES_WITHOUT_FAQ_MATCH[variant]


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _invite_operator(client, db_session, owner_token: str) -> str:
    email = "operator@example.com"
    assert (
        client.post(
            "/api/v1/companies/invitations",
            json={"email": email},
            headers=_auth(owner_token),
        ).status_code
        == 201
    )
    invitation = db_session.scalar(select(Invitation).where(Invitation.email == email))
    response = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": invitation.token,
            "name": "Operador",
            "password": "operatorpass",
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _setup(client, db_session, *, behavior: str = "ignore_messages"):
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Loja A",
            "owner_name": "Dono",
            "email": "owner@example.com",
            "password": "supersecret",
        },
    ).json()
    token = signup["access_token"]
    channel = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram"},
        headers=_auth(token),
    ).json()
    assert (
        client.patch(
            f"/api/v1/channels/{channel['id']}",
            json={"is_active": True},
            headers=_auth(token),
        ).status_code
        == 200
    )
    channel_model = db_session.get(Channel, channel["id"])
    channel_model.external_account_id = "account-test-001"
    channel_model.connection_status = "connected"
    channel_model.can_post = True
    db_session.commit()
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": "Atendente",
            "objective": "Atender clientes.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
            "outside_hours_behavior": behavior,
            "outside_hours_message": (
                "Retornaremos no próximo horário útil." if behavior == "automatic_reply" else None
            ),
        },
        headers=_auth(token),
    ).json()
    assert (
        client.post(f"/api/v1/agents/{agent['id']}/activate", headers=_auth(token)).status_code
        == 200
    )
    knowledge_base = client.post(
        "/api/v1/knowledge/bases",
        json={"name": "Geral"},
        headers=_auth(token),
    ).json()
    assert (
        client.post(
            f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
            json={
                "question": "Qual é o horário de atendimento?",
                "answer": "De segunda a sexta, das 8h às 18h.",
            },
            headers=_auth(token),
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/v1/agents/{agent['id']}/knowledge-bases",
            json={"knowledge_base_ids": [knowledge_base["id"]]},
            headers=_auth(token),
        ).status_code
        == 200
    )
    company = db_session.scalar(select(Company).where(Company.name == "Loja A"))
    return token, company, channel, agent


def _setup_scheduling(client, db_session, token: str) -> None:
    knowledge_base = db_session.scalar(
        select(KnowledgeBase).where(KnowledgeBase.name == "Geral")
    )
    agent = db_session.scalar(select(Agent).where(Agent.name == "Atendente"))
    agent.appointments_enabled = True
    db_session.commit()
    service = client.post(
        f"/api/v1/knowledge/bases/{knowledge_base.id}/services",
        json={
            "name": "Corte de cabelo",
            "price_mode": "fixed",
            "price_amount": "45.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 45,
            "requires_scheduling": True,
        },
        headers=_auth(token),
    ).json()
    for name in ("Ana", "Rafael"):
        professional = client.post(
            "/api/v1/scheduling/professionals",
            json={"name": name, "timezone": "America/Fortaleza"},
            headers=_auth(token),
        ).json()
        assert (
            client.put(
                f"/api/v1/scheduling/professionals/{professional['id']}/services",
                json={"services": [{"service_id": service["id"]}]},
                headers=_auth(token),
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"/api/v1/scheduling/professionals/{professional['id']}/availability",
                json={
                    "rules": [
                        {
                            "weekday": weekday,
                            "start_time": "08:00",
                            "end_time": "18:00",
                        }
                        for weekday in range(7)
                    ]
                },
                headers=_auth(token),
            ).status_code
            == 200
        )


def _inbound(
    channel_id,
    number: int,
    content: str,
    *,
    provider: str = "zernio-test",
    username: str | None = None,
) -> NormalizedInboundMessage:
    return NormalizedInboundMessage(
        channel_id=channel_id,
        provider=provider,
        external_customer_id="customer-1",
        external_customer_username=username,
        external_conversation_id="conversation-1",
        external_message_id=f"message-{number}",
        customer_display_name="Maria",
        content=content,
        occurred_at=datetime(2026, 7, 20, 12, 0, tzinfo=UTC),
    )


def test_pipeline_persists_ai_response_and_uses_recent_history(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    # Spec 0005: os dois turnos chegam ao modelo; o segundo recebe o
    # primeiro como turnos reais user/assistant.
    first = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, FAQ_DIRECT_MESSAGE)
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, _message_without_faq_match(1)),
    )

    assert first.action == second.action == ProcessingAction.AI_RESPONSE_PENDING
    assert first.ai_called is True
    assert second.ai_called is True
    assert first.channel_message_sent is False
    assert first.outbound_message.delivery_status == "pending"
    assert first.outbound_message.in_reply_to_message_id == first.inbound_message.id
    assert first.inbound_message.automation_action == "ai_response_pending"
    assert len(provider.calls) == 2
    second_turn = provider.calls[1]
    assert [message.role for message in second_turn] == [
        "system", "user", "assistant", "user"
    ]
    assert second_turn[1].content == FAQ_DIRECT_MESSAGE
    assert second_turn[2].content == "Atendemos de segunda a sexta, das 8h às 18h."
    assert second_turn[3].content.endswith(_message_without_faq_match(1))
    messages = client.get(
        f"/api/v1/conversations/{first.conversation.id}/messages",
        headers=_auth(token),
    ).json()
    assert len(messages) == 4
    assert messages[-1]["ai_sources"][0]["kind"] == "faq"
    usage_records = db_session.scalars(
        select(AIUsageRecord).order_by(AIUsageRecord.started_at)
    ).all()
    assert len(usage_records) == 2
    assert all(record.status == "succeeded" for record in usage_records)
    assert all(record.total_tokens == 30 for record in usage_records)
    assert usage_records[1].conversation_id == second.conversation.id
    assert usage_records[1].inbound_message_id == second.inbound_message.id
    assert usage_records[1].outbound_message_id == second.outbound_message.id
    delivery_jobs = db_session.scalars(
        select(ConversationJob).where(
            ConversationJob.job_type == ConversationJobType.DELIVER_OUTBOUND
        )
    ).all()
    assert len(delivery_jobs) == 2
    assert all(job.status == ConversationJobStatus.PENDING for job in delivery_jobs)


def test_structured_retrieval_understands_business_hours_as_funcionamento(
    client, db_session
) -> None:
    _token, company, _channel, agent = _setup(client, db_session)

    result = retrieval.search_structured_knowledge(
        db_session,
        company,
        uuid.UUID(agent["id"]),
        "E o horário de funcionamento?",
        limit=5,
    )

    assert result.evidence
    assert result.evidence[0].title == "Qual é o horário de atendimento?"


def test_structured_retrieval_prioritizes_scheduling_faq_over_institutional(
    client, db_session
) -> None:
    token, company, _channel, agent = _setup(client, db_session)
    knowledge_base = db_session.scalar(
        select(KnowledgeBase).where(KnowledgeBase.name == "Geral")
    )
    assert (
        client.post(
            f"/api/v1/knowledge/bases/{knowledge_base.id}/faqs",
            json={
                "question": "O que a empresa oferece?",
                "answer": (
                    "Oferecemos serviços diversos. Quando o cliente quiser "
                    "agendar, consultamos a disponibilidade real antes de confirmar."
                ),
            },
            headers=_auth(token),
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/knowledge/bases/{knowledge_base.id}/faqs",
            json={
                "question": "A empresa atende por ordem de chegada?",
                "answer": (
                    "Atendemos preferencialmente com horário agendado. Encaixes "
                    "podem ocorrer, mas dependem da disponibilidade do dia."
                ),
            },
            headers=_auth(token),
        ).status_code
        == 201
    )

    result = retrieval.search_structured_knowledge(
        db_session,
        company,
        uuid.UUID(agent["id"]),
        "A empresa atende por ordem de chegada ou agendamento?",
        limit=5,
    )

    assert result.evidence
    assert result.evidence[0].title == "A empresa atende por ordem de chegada?"


def test_pipeline_creates_appointment_after_explicit_confirmation(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            1,
            "Quero agendar corte de cabelo amanhã",
            username="maria_cliente",
        ),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Quero com o Rafael às 08:00"),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Sim, pode confirmar"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Encontrei estes horários" in first.outbound_message.content
    assert "opções disponíveis" in first.outbound_message.content
    assert "Pela manhã" in first.outbound_message.content
    assert "À tarde" in first.outbound_message.content
    assert "Ana" in first.outbound_message.content
    assert "Rafael" in first.outbound_message.content
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Posso confirmar" in second.outbound_message.content
    assert "sim, pode confirmar" in second.outbound_message.content
    assert "Rafael" in second.outbound_message.content
    assert third.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Agendamento confirmado" in third.outbound_message.content
    assert "08:00" in third.outbound_message.content
    assert "11:00" not in third.outbound_message.content
    assert "Se precisar mudar algo depois" in third.outbound_message.content
    assert db_session.scalar(select(func.count()).select_from(Appointment)) == 1
    appointment = db_session.scalar(select(Appointment))
    assert appointment.customer_contact_snapshot == "@maria_cliente"
    draft = db_session.scalar(select(AppointmentDraft))
    assert draft.status == "completed"
    assert draft.completed_appointment_id is not None
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_answers_thanks_after_appointment_without_rag(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero agendar corte de cabelo amanhã"),
    )
    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Quero com o Rafael às 08:00"),
    )
    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Sim, pode confirmar"),
    )
    thanks = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 4, "Tá bem, obrigado!"),
    )

    assert thanks.action == ProcessingAction.AI_RESPONSE_PENDING
    assert thanks.outbound_message.ai_sources == []
    assert "eu que agradeço" in thanks.outbound_message.content.casefold()
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_keeps_open_appointment_draft_for_followup_details(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Posso fazer um agendamento com vcs?"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            2,
            "Quero um corte masculino, pro dia 30, não tenho preferência por profissional",
        ),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "A tarde, umas 15h se tiver disponibilidade"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "serviço" in first.outbound_message.content.casefold()
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    # Com serviço e data, a V1 já oferece horários agrupados por período (8032564).
    assert "encontrei estes horários" in second.outbound_message.content.casefold()
    assert "qual opção você prefere" in second.outbound_message.content.casefold()
    assert third.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert third.outbound_message.needs_human is False
    assert third.outbound_message.warning_codes == []
    assert (
        "encontrei estes horários" in third.outbound_message.content.casefold()
        or "posso confirmar" in third.outbound_message.content.casefold()
    )
    assert db_session.scalar(select(func.count()).select_from(AppointmentDraft)) == 1
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_does_not_simulate_appointment_with_rag(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Gostaria de realizar um agendamento"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            2,
            "Quero um corte masculino, para o dia 30, pela tarde umas 15h, "
            "não tenho preferência por profissional",
        ),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Pode prosseguir"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert first.outbound_message.ai_sources == []
    assert "serviço" in first.outbound_message.content.casefold()
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert second.outbound_message.ai_sources == []
    assert "posso confirmar" in second.outbound_message.content.casefold()
    assert third.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert third.outbound_message.ai_sources == []
    assert "agendamento confirmado" in third.outbound_message.content.casefold()
    assert db_session.scalar(select(func.count()).select_from(Appointment)) == 1
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_starts_appointment_from_single_sentence_details(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            1,
            "Queria passar dia 30 às 15h para corte masculino, qualquer profissional",
        ),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Pode confirmar"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert first.outbound_message.ai_sources == []
    assert "posso confirmar" in first.outbound_message.content.casefold()
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "agendamento confirmado" in second.outbound_message.content.casefold()
    assert db_session.scalar(select(func.count()).select_from(Appointment)) == 1
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_uses_optional_extractor_without_general_ai(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA geral não deveria ser chamada")),
    )
    # Data relativa: a fixa "30/07/2026" ficou no passado e não teria horários.
    future_date = (datetime.now(UTC) + timedelta(days=3)).strftime("%d/%m/%Y")
    monkeypatch.setattr(
        appointment_extractor,
        "extract_appointment_parameters",
        lambda _message, today: appointment_extractor.AppointmentExtractionSuggestion(
            action="create",
            service_text="corte de cabelo",
            date_text=future_date,
            time_text="15h",
            period="tarde",
            no_professional_preference=True,
            confidence=0.94,
        ),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Queria passar no fim do mês depois do almoço"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Pode confirmar"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert first.outbound_message.ai_sources == []
    assert "posso confirmar" in first.outbound_message.content.casefold()
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "agendamento confirmado" in second.outbound_message.content.casefold()
    assert db_session.scalar(select(func.count()).select_from(Appointment)) == 1
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_blocks_appointment_like_message_from_rag_when_disabled(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    agent = db_session.scalar(select(Agent).where(Agent.name == "Atendente"))
    agent.appointments_enabled = False
    db_session.commit()
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Queria passar dia 30 às 15h para corte masculino"),
    )

    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message is not None
    assert result.outbound_message.ai_sources == []
    assert result.outbound_message.warning_codes == ["appointment_disabled"]
    assert "não posso realizar agendamentos" in result.outbound_message.content
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_requests_human_when_appointment_intent_is_disabled(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    agent = db_session.scalar(select(Agent).where(Agent.name == "Atendente"))
    agent.appointments_enabled = False
    db_session.commit()
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Consegue fazer agendamento para mim?"),
    )

    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.ai_called is False
    assert result.outbound_message is not None
    assert "não posso realizar agendamentos" in result.outbound_message.content
    assert result.outbound_message.needs_human is True
    assert result.outbound_message.warning_codes == ["appointment_disabled"]
    assert db_session.scalar(select(func.count()).select_from(AppointmentDraft)) == 0


def test_pipeline_does_not_handoff_appointment_info_question_when_disabled(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    knowledge_base = db_session.scalar(
        select(KnowledgeBase).where(KnowledgeBase.name == "Geral")
    )
    assert (
        client.post(
            f"/api/v1/knowledge/bases/{knowledge_base.id}/faqs",
            json={
                "question": "A empresa atende por ordem de chegada?",
                "answer": (
                    "Atendemos preferencialmente com horário agendado. Encaixes "
                    "podem ocorrer, mas dependem da disponibilidade do dia."
                ),
            },
            headers=_auth(token),
        ).status_code
        == 201
    )
    agent = db_session.scalar(select(Agent).where(Agent.name == "Atendente"))
    agent.appointments_enabled = False
    db_session.commit()
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    result = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            1,
            "Vocês trabalham com agendamento? Ou é por ordem de chegada?",
        ),
    )

    assert result.action == ProcessingAction.AI_RESPONSE_PENDING
    assert result.ai_called is True
    assert result.outbound_message is not None
    assert result.outbound_message.needs_human is False
    assert result.outbound_message.warning_codes == []
    assert db_session.scalar(select(func.count()).select_from(AppointmentDraft)) == 0


def test_pipeline_offers_human_before_handoff_on_missing_knowledge(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Vocês entregam na Lua?"),
    )

    assert first.action == ProcessingAction.AI_RESPONSE_PENDING
    assert first.outbound_message is not None
    assert first.outbound_message.needs_human is False
    assert first.outbound_message.warning_codes == ["human_offer_pending"]
    assert "quer que eu chame um atendente humano" in first.outbound_message.content.casefold()
    assert first.conversation.status == "open"
    assert not provider.prompts

    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Pode chamar sim"),
    )

    assert second.action == ProcessingAction.WAITING_HUMAN
    assert second.outbound_message is not None
    assert second.outbound_message.needs_human is True
    assert second.outbound_message.warning_codes == ["human_offer_accepted"]
    assert "vou chamar um atendente humano" in second.outbound_message.content.casefold()
    assert second.conversation.status == "waiting_human"


def test_pipeline_allows_customer_to_decline_human_offer(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Vocês entregam na Lua?"),
    )

    assert first.outbound_message is not None
    assert first.outbound_message.warning_codes == ["human_offer_pending"]
    assert first.conversation.status == "open"

    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Não precisa.."),
    )

    assert second.action == ProcessingAction.AI_RESPONSE_PENDING
    assert second.outbound_message is not None
    assert second.outbound_message.needs_human is False
    assert second.outbound_message.warning_codes == ["human_offer_declined"]
    assert "não vou chamar" in second.outbound_message.content.casefold()
    assert second.conversation.status == "open"


def test_pipeline_answers_agent_identity_without_handoff_or_model(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Você é uma agente virtual?"),
    )

    assert result.action == ProcessingAction.AI_RESPONSE_PENDING
    assert result.outbound_message is not None
    assert result.outbound_message.needs_human is False
    assert "sou um assistente virtual" in result.outbound_message.content.casefold()
    assert "não humano" in result.outbound_message.content.casefold()


def test_pipeline_handoffs_immediately_when_customer_asks_for_human(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero falar com um atendente"),
    )

    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message is not None
    assert result.outbound_message.needs_human is True
    assert result.outbound_message.warning_codes == ["human_requested"]


def test_pipeline_combines_professional_and_time_preferences(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            1,
            "Queria fazer um agendamento de corte de cabelo",
        ),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            2,
            "Quero que seja na próxima quarta-feira, tem o horário de 15h disponível?",
        ),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Tem horário de tarde?"),
    )
    fourth = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 4, "Pode ser com a Ana"),
    )
    fifth = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 5, "8 horas com a Ana"),
    )

    assert "Para qual data" in first.outbound_message.content
    # Serviço, data e hora completos: a V1 confirma direto em vez de listar.
    assert "Posso confirmar" in second.outbound_message.content
    assert "às 15:00" in second.outbound_message.content
    # 15h já é tarde: a V1 mantém a proposta em vez de listar a tarde.
    assert "Posso confirmar" in third.outbound_message.content
    assert "às 15:00" in third.outbound_message.content
    # TODO 0002: ver QUADRO (candidata de agenda). Sem horários ofertados, a
    # V1 não reconhece o profissional já proposto e trata "Pode ser com a Ana"
    # como assunto paralelo.
    assert "cancelar essa tentativa" in fourth.outbound_message.content
    assert "com Rafael" not in fourth.outbound_message.content
    assert "Posso confirmar" in fifth.outbound_message.content
    assert "com Ana" in fifth.outbound_message.content
    assert "às 08:00" in fifth.outbound_message.content


def test_pipeline_handles_another_appointment_without_general_ai(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            1,
            "Valentino eu queria fazer um outro agendamento para o dia 30, é possível?",
        ),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(
            channel["id"],
            2,
            "Quero corte de cabelo, umas 15h, sem preferência por profissional",
        ),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Qual serviço" in first.outbound_message.content
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    # Serviço, data, hora e "sem preferência": a V1 confirma direto.
    assert "Posso confirmar" in second.outbound_message.content
    assert "às 15:00" in second.outbound_message.content
    assert db_session.scalar(select(func.count()).select_from(Appointment)) == 0
    draft = db_session.scalar(select(AppointmentDraft))
    assert draft.status == "awaiting_confirmation"


def test_pipeline_answers_existing_customer_appointment_status(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero agendar corte de cabelo amanhã"),
    )
    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Quero com o Rafael às 08:00"),
    )
    process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Sim, pode confirmar"),
    )
    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 4, "Está tudo certo com meu agendamento?"),
    )

    assert result.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Está tudo certo" in result.outbound_message.content
    assert "Corte de cabelo" in result.outbound_message.content
    assert "Rafael" in result.outbound_message.content


def test_pipeline_cancels_appointment_draft_and_returns_to_general_ai(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero agendar corte de cabelo amanhã"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Quero cancelar o agendamento"),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, _message_without_faq_match()),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "cancelei essa tentativa" in second.outbound_message.content
    assert second.outbound_message.warning_codes == []
    draft = db_session.scalar(select(AppointmentDraft))
    assert draft.status == "cancelled"
    assert third.action == ProcessingAction.AI_RESPONSE_PENDING
    assert third.ai_called is True
    assert len(provider.prompts) == 1


def test_pipeline_reminds_active_appointment_draft_on_simple_greeting(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero agendar corte de cabelo amanhã"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Olá tudo bem?"),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Encontrei estes horários" in first.outbound_message.content
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "Ainda estou com seu agendamento" in second.outbound_message.content
    assert "Corte de cabelo" in second.outbound_message.content
    assert "não quero mais" in second.outbound_message.content
    assert "Encontrei estes horários" not in second.outbound_message.content
    draft = db_session.scalar(select(AppointmentDraft))
    assert draft.status == "awaiting_slot"


def test_pipeline_pauses_active_appointment_draft_on_off_topic_message(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    _setup_scheduling(client, db_session, token)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    first = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Quero agendar corte de cabelo amanhã"),
    )
    second = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, "Qual o endereço de vocês?"),
    )
    third = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 3, "Sim, cancelar"),
    )
    fourth = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 4, _message_without_faq_match()),
    )

    assert first.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert second.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "agendamento de Corte de cabelo" in second.outbound_message.content
    assert "sim, cancelar" in second.outbound_message.content
    assert "Encontrei estes horários" not in second.outbound_message.content
    assert third.action == ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    assert "cancelei essa tentativa" in third.outbound_message.content
    draft = db_session.scalar(select(AppointmentDraft))
    assert draft.status == "cancelled"
    assert fourth.action == ProcessingAction.AI_RESPONSE_PENDING
    assert len(provider.prompts) == 1


def test_pipeline_answers_simple_greeting_without_calling_ai(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "iai tudo bem?")
    )

    assert result.action == ProcessingAction.AI_RESPONSE_PENDING
    assert result.ai_called is True
    assert "Como posso te ajudar" in result.outbound_message.content
    assert provider.prompts == []
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_pipeline_answers_thanks_without_calling_ai(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Obrigado!")
    )

    assert result.action == ProcessingAction.AI_RESPONSE_PENDING
    assert "agradeço" in result.outbound_message.content
    assert provider.prompts == []
    assert db_session.scalar(select(func.count()).select_from(AIUsageRecord)) == 0


def test_duplicate_inbound_does_not_call_ai_or_create_second_response(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    inbound = _inbound(channel["id"], 1, _message_without_faq_match())

    first = process_inbound_message(db_session, company, inbound)
    duplicate = process_inbound_message(db_session, company, inbound)

    assert first.action == ProcessingAction.AI_RESPONSE_PENDING
    assert duplicate.action == ProcessingAction.DUPLICATE
    assert len(provider.prompts) == 1
    assert db_session.scalar(select(func.count()).select_from(Message)) == 2


def test_pipeline_stops_ai_while_waiting_or_under_human_service(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    first = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, _message_without_faq_match())
    )
    assert (
        client.post(
            f"/api/v1/conversations/{first.conversation.id}/request-handoff",
            json={"reason": "Revisão manual"},
            headers=_auth(token),
        ).status_code
        == 200
    )

    waiting = process_inbound_message(
        db_session, company, _inbound(channel["id"], 2, "Ainda estou aguardando.")
    )
    assert waiting.action == ProcessingAction.WAITING_HUMAN
    assert len(provider.prompts) == 1
    assert (
        client.post(
            f"/api/v1/conversations/{first.conversation.id}/claim",
            headers=_auth(token),
        ).status_code
        == 200
    )
    human = process_inbound_message(
        db_session, company, _inbound(channel["id"], 3, "Olá, atendente?")
    )
    assert human.action == ProcessingAction.HUMAN_ACTIVE
    assert len(provider.prompts) == 1


@pytest.mark.parametrize(
    ("behavior", "expected_action", "has_reply", "conversation_status"),
    [
        ("ignore_messages", "outside_hours_ignored", False, "open"),
        ("automatic_reply", "outside_hours_auto_reply", True, "open"),
        ("pause_automatically", "agent_paused", False, "waiting_human"),
    ],
)
def test_outside_hours_behavior_never_calls_ai(
    client,
    db_session,
    monkeypatch,
    behavior,
    expected_action,
    has_reply,
    conversation_status,
) -> None:
    token, company, channel, agent = _setup(client, db_session, behavior=behavior)
    assert (
        client.patch(
            f"/api/v1/agents/{agent['id']}",
            json={"weekly_schedule": {"tuesday": [{"start": "08:00", "end": "09:00"}]}},
            headers=_auth(token),
        ).status_code
        == 200
    )
    monkeypatch.setattr(
        ai_engine,
        "get_ai_provider",
        lambda: (_ for _ in ()).throw(AssertionError("IA não deveria ser chamada")),
    )

    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Qual é o horário?"),
    )
    assert result.action == expected_action
    assert (result.outbound_message is not None) is has_reply
    assert result.conversation.status == conversation_status
    assert result.ai_called is False


def test_memory_reset_excludes_old_history_and_closed_duplicate_stays_closed(
    client, db_session, monkeypatch
) -> None:
    token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    first_inbound = _inbound(channel["id"], 1, _message_without_faq_match())
    first = process_inbound_message(db_session, company, first_inbound)
    assert (
        client.post(
            f"/api/v1/conversations/{first.conversation.id}/close",
            headers=_auth(token),
        ).status_code
        == 200
    )

    duplicate = process_inbound_message(db_session, company, first_inbound)
    assert duplicate.action == ProcessingAction.DUPLICATE
    assert duplicate.conversation.status == "closed"
    assert (
        client.post(
            f"/api/v1/conversations/{first.conversation.id}/reset-memory",
            headers=_auth(token),
        ).status_code
        == 200
    )

    reopened = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, _message_without_faq_match(1)),
    )
    assert reopened.action == ProcessingAction.AI_RESPONSE_PENDING
    assert reopened.conversation.status == "open"
    assert len(provider.prompts) == 2
    assert _message_without_faq_match(1) in provider.prompts[-1]
    assert _message_without_faq_match() not in provider.prompts[-1]


def test_processing_lease_defers_next_message_and_retry_resumes(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    first = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, _message_without_faq_match())
    )
    assert (
        service.claim_ai_processing(
            db_session,
            company,
            first.conversation.id,
            first.inbound_message.id,
            lease_seconds=120,
        )
        is not None
    )

    deferred = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 2, _message_without_faq_match(1)),
    )
    assert deferred.action == ProcessingAction.PROCESSING_DEFERRED
    assert len(provider.prompts) == 1
    processing_job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.job_type == ConversationJobType.PROCESS_INBOUND,
            ConversationJob.inbound_message_id == deferred.inbound_message.id,
        )
    )
    assert processing_job is not None
    service.release_ai_processing(
        db_session, company, first.conversation.id, first.inbound_message.id
    )

    assert outbox.execute_job_by_id(processing_job.id) is True
    db_session.expire_all()
    assert db_session.get(ConversationJob, processing_job.id).status == "completed"
    assert len(provider.prompts) == 2
    assert db_session.scalar(select(func.count()).select_from(Message)) == 4


def test_delivery_outbox_marks_message_sent_with_idempotency_key(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Qual é o horário?")
    )
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )
    adapter = FakeDeliveryAdapter()

    assert outbox.execute_job_by_id(job.id, adapter=adapter) is True
    db_session.expire_all()
    refreshed_job = db_session.get(ConversationJob, job.id)
    message = db_session.get(Message, result.outbound_message.id)
    assert refreshed_job.status == "completed"
    assert refreshed_job.attempts == 1
    assert message.delivery_status == "sent"
    assert message.external_message_id == "external-outbound-1"
    assert adapter.requests[0].idempotency_key == str(message.id)


def test_delivery_outbox_retries_and_moves_to_dead_letter(client, db_session, monkeypatch) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Qual é o horário?")
    )
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )
    job.max_attempts = 2
    db_session.commit()

    assert outbox.execute_job_by_id(job.id, adapter=FailingDeliveryAdapter()) is False
    db_session.expire_all()
    first_attempt = db_session.get(ConversationJob, job.id)
    assert first_attempt.status == "pending"
    assert first_attempt.attempts == 1
    assert first_attempt.available_at > datetime.now(UTC)
    first_attempt.available_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    assert outbox.execute_job_by_id(job.id, adapter=FailingDeliveryAdapter()) is False
    db_session.expire_all()
    dead_job = db_session.get(ConversationJob, job.id)
    message = db_session.get(Message, result.outbound_message.id)
    assert dead_job.status == "dead_letter"
    assert dead_job.attempts == 2
    assert dead_job.last_error_code == "provider_timeout"
    assert message.delivery_status == "failed"


def test_outbox_dashboard_is_tenant_isolated_and_owner_requeues_dead_letter(
    client, db_session, monkeypatch
) -> None:
    owner_token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Qual é o horário?")
    )
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )
    job.max_attempts = 1
    db_session.commit()
    assert outbox.execute_job_by_id(job.id, adapter=FailingDeliveryAdapter()) is False

    summary = client.get("/api/v1/conversations/outbox/summary", headers=_auth(owner_token))
    assert summary.status_code == 200
    assert summary.json()["dead_letter"] == 1
    assert summary.json()["delivery_mode"] in {
        "disabled",
        "simulated",
        "zernio_manual",
        "zernio_auto",
    }
    listed = client.get(
        "/api/v1/conversations/outbox/jobs?job_status=dead_letter",
        headers=_auth(owner_token),
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [str(job.id)]

    operator_token = _invite_operator(client, db_session, owner_token)
    assert (
        client.get("/api/v1/conversations/outbox/jobs", headers=_auth(operator_token)).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/conversations/outbox/jobs/{job.id}/requeue",
            headers=_auth(operator_token),
        ).status_code
        == 403
    )

    other = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Loja B",
            "owner_name": "Outro",
            "email": "other@example.com",
            "password": "supersecret",
        },
    ).json()
    assert (
        client.post(
            f"/api/v1/conversations/outbox/jobs/{job.id}/requeue",
            headers=_auth(other["access_token"]),
        ).status_code
        == 404
    )

    requeued = client.post(
        f"/api/v1/conversations/outbox/jobs/{job.id}/requeue",
        headers=_auth(owner_token),
    )
    assert requeued.status_code == 200
    assert requeued.json()["status"] == "pending"
    assert requeued.json()["attempts"] == 0
    assert requeued.json()["requeue_count"] == 1
    assert requeued.json()["last_requeued_by_user_id"] is not None
    db_session.expire_all()
    assert db_session.get(Message, result.outbound_message.id).delivery_status == "pending"


def test_simulated_adapter_is_blocked_outside_development(monkeypatch) -> None:
    monkeypatch.setattr(
        outbox,
        "get_settings",
        lambda: SimpleNamespace(channel_delivery_mode="simulated", app_env="production"),
    )
    with pytest.raises(outbox.PermanentJobError) as exc:
        outbox.get_delivery_adapter("zernio")
    assert exc.value.code == "simulated_adapter_forbidden"

    monkeypatch.setattr(
        outbox,
        "get_settings",
        lambda: SimpleNamespace(channel_delivery_mode="simulated", app_env="development"),
    )
    adapter = outbox.get_delivery_adapter("zernio")
    receipt = adapter.deliver(
        DeliveryRequest(
            provider="zernio",
            channel_type="instagram",
            channel_external_account_id=None,
            recipient_external_id="customer-1",
            conversation_external_id="conversation-1",
            content="Teste local",
            idempotency_key="message-1",
        )
    )
    assert receipt.external_message_id == "simulated-message-1"


def test_manual_zernio_delivery_requires_feature_flag_and_owner_authorization(
    client, db_session, monkeypatch
) -> None:
    owner_token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Qual é o horário?", provider="zernio"),
    )
    channel_model = db_session.get(Channel, channel["id"])
    channel_model.external_account_id = "account-test-001"
    channel_model.connection_status = "connected"
    channel_model.can_post = True
    db_session.commit()
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )
    settings = SimpleNamespace(
        channel_delivery_mode="zernio_manual",
        zernio_send_enabled=False,
        conversation_outbox_lease_seconds=120,
    )
    monkeypatch.setattr(outbox, "get_settings", lambda: settings)

    disabled = client.post(
        f"/api/v1/conversations/outbox/jobs/{job.id}/authorize-delivery",
        json={"confirm": True},
        headers=_auth(owner_token),
    )
    assert disabled.status_code == 409
    assert outbox.execute_job_by_id(job.id, adapter=FakeDeliveryAdapter()) is False
    db_session.expire_all()
    assert db_session.get(ConversationJob, job.id).attempts == 0

    settings.zernio_send_enabled = True
    dispatched = []

    class FakeActor:
        @staticmethod
        def send(job_id):
            dispatched.append(job_id)

    monkeypatch.setattr(
        "app.workers.tasks.process_conversation_job",
        FakeActor,
    )
    authorized = client.post(
        f"/api/v1/conversations/outbox/jobs/{job.id}/authorize-delivery",
        json={"confirm": True},
        headers=_auth(owner_token),
    )
    assert authorized.status_code == 202
    assert authorized.json()["delivery_authorized_at"] is not None
    assert authorized.json()["delivery_authorized_by_user_id"] is not None
    assert dispatched == [str(job.id)]

    assert outbox.execute_job_by_id(job.id, adapter=FakeDeliveryAdapter()) is True
    db_session.expire_all()
    assert db_session.get(ConversationJob, job.id).status == "completed"
    assert db_session.get(Message, result.outbound_message.id).delivery_status == "sent"


def test_automatic_zernio_delivery_dispatches_without_owner_authorization(
    client, db_session, monkeypatch
) -> None:
    _owner_token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    settings = SimpleNamespace(
        app_env="development",
        channel_delivery_mode="zernio_auto",
        zernio_send_enabled=False,
        conversation_outbox_max_attempts=5,
        conversation_outbox_lease_seconds=120,
    )
    monkeypatch.setattr(outbox, "get_settings", lambda: settings)
    dispatched: list[str] = []

    class FakeActor:
        @staticmethod
        def send(job_id):
            dispatched.append(job_id)

    monkeypatch.setattr("app.workers.tasks.process_conversation_job", FakeActor)
    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Qual é o horário?", provider="zernio"),
    )
    channel_model = db_session.get(Channel, channel["id"])
    channel_model.external_account_id = "account-test-automatic"
    channel_model.connection_status = "connected"
    channel_model.can_post = True
    db_session.commit()
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )

    assert dispatched == []
    assert job.delivery_authorized_at is None
    assert outbox.execute_job_by_id(job.id, adapter=FakeDeliveryAdapter()) is False
    db_session.expire_all()
    assert db_session.get(ConversationJob, job.id).attempts == 0

    settings.zernio_send_enabled = True
    outbox._dispatch_automatic_delivery(job.id)
    assert dispatched == [str(job.id)]
    assert outbox.execute_job_by_id(job.id, adapter=FakeDeliveryAdapter()) is True
    db_session.expire_all()
    assert db_session.get(ConversationJob, job.id).status == "completed"
    assert db_session.get(Message, result.outbound_message.id).delivery_status == "sent"


def test_delivery_authorization_requires_literal_confirmation(client, db_session) -> None:
    owner_token, _company, _channel, _agent = _setup(client, db_session)

    response = client.post(
        "/api/v1/conversations/outbox/jobs/00000000-0000-0000-0000-000000000001/authorize-delivery",
        json={"confirm": False},
        headers=_auth(owner_token),
    )

    assert response.status_code == 422


def test_uncertain_delivery_dead_letters_without_marking_message_failed(
    client, db_session, monkeypatch
) -> None:
    owner_token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    result = process_inbound_message(
        db_session,
        company,
        _inbound(channel["id"], 1, "Qual é o horário?", provider="zernio"),
    )
    channel_model = db_session.get(Channel, channel["id"])
    channel_model.external_account_id = "account-test-001"
    channel_model.connection_status = "connected"
    channel_model.can_post = True
    db_session.commit()
    job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == result.outbound_message.id
        )
    )
    settings = SimpleNamespace(
        channel_delivery_mode="zernio_manual",
        zernio_send_enabled=True,
        conversation_outbox_lease_seconds=120,
    )
    monkeypatch.setattr(outbox, "get_settings", lambda: settings)

    class FakeActor:
        @staticmethod
        def send(_job_id):
            return None

    monkeypatch.setattr("app.workers.tasks.process_conversation_job", FakeActor)
    authorized = client.post(
        f"/api/v1/conversations/outbox/jobs/{job.id}/authorize-delivery",
        json={"confirm": True},
        headers=_auth(owner_token),
    )
    assert authorized.status_code == 202

    assert outbox.execute_job_by_id(job.id, adapter=UncertainDeliveryAdapter()) is False
    db_session.expire_all()
    failed_job = db_session.get(ConversationJob, job.id)
    message = db_session.get(Message, result.outbound_message.id)
    assert failed_job.status == ConversationJobStatus.DEAD_LETTER
    assert failed_job.attempts == 1
    assert failed_job.last_error_code == "zernio_delivery_uncertain"
    assert message.delivery_status == MessageDeliveryStatus.PENDING


def test_local_channel_gateway_deduplicates_inbound_fixture(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)
    payload = _fixture("inbound_message.json")
    payload["channel_id"] = channel["id"]
    # O texto da fixture é respondido pela FAQ sem modelo; aqui o objetivo é
    # provar que a IA roda uma única vez apesar do evento duplicado.
    payload["content"] = _message_without_faq_match()
    event = gateway.parse_simulated_event(payload)

    first = gateway.ingest_event(db_session, company, event)
    duplicate = gateway.ingest_event(db_session, company, event)

    assert first.status == "processed"
    assert first.outcome == "ai_response_pending"
    assert first.duplicate is False
    assert duplicate.event_id == first.event_id
    assert duplicate.duplicate is True
    assert len(provider.prompts) == 1
    assert db_session.scalar(select(func.count()).select_from(ChannelEvent)) == 1
    assert db_session.scalar(select(func.count()).select_from(Message)) == 2


def test_local_gateway_reconciles_delivery_and_moves_provider_failure_to_dead_letter(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    processed = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Qual é o horário?")
    )
    delivery_job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == processed.outbound_message.id
        )
    )
    assert outbox.execute_job_by_id(delivery_job.id, adapter=FakeDeliveryAdapter()) is True
    db_session.expire_all()

    failed_payload = _fixture("delivery_status.json")
    failed_payload["channel_id"] = channel["id"]
    failed_payload["provider"] = "zernio-test"
    failed_payload["delivery_status"] = "failed"
    failed = gateway.ingest_event(
        db_session, company, gateway.parse_simulated_event(failed_payload)
    )
    db_session.expire_all()
    assert failed.outcome == "status_applied"
    assert db_session.get(Message, processed.outbound_message.id).delivery_status == "failed"
    assert db_session.get(ConversationJob, delivery_job.id).status == "dead_letter"

    pending_payload = _fixture("delivery_status.json")
    pending_payload.update(
        {
            "external_event_id": "event-delivery-late",
            "channel_id": channel["id"],
            "external_message_id": "late-external-message",
            "delivery_status": "read",
        }
    )
    pending_event = gateway.parse_simulated_event(pending_payload)
    pending = gateway.ingest_event(db_session, company, pending_event)
    assert pending.status == "pending_reconciliation"

    late_message = service.append_message(
        db_session,
        company,
        processed.conversation.id,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.AGENT,
        content="Mensagem confirmada depois do evento.",
        delivery_status=MessageDeliveryStatus.SENT,
        external_provider="simulated",
        external_message_id="late-external-message",
    )
    assert gateway.reconcile_pending_delivery_events() == 1
    db_session.expire_all()
    reconciled = db_session.get(ChannelEvent, pending.event_id)
    assert reconciled.status == "processed"
    assert reconciled.message_id == late_message.id
    assert db_session.get(Message, late_message.id).delivery_status == "read"


def test_outbox_receipt_reconciles_early_failure_without_overwriting_dead_letter(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", FakeChatProvider)
    processed = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Qual é o horário?")
    )
    delivery_job = db_session.scalar(
        select(ConversationJob).where(
            ConversationJob.outbound_message_id == processed.outbound_message.id
        )
    )
    payload = _fixture("delivery_status.json")
    payload.update(
        {
            "external_event_id": "event-failed-before-receipt",
            "channel_id": channel["id"],
            "provider": "zernio-test",
            "external_message_id": "external-outbound-1",
            "delivery_status": "failed",
        }
    )
    early = gateway.ingest_event(db_session, company, gateway.parse_simulated_event(payload))
    assert early.status == "pending_reconciliation"

    assert outbox.execute_job_by_id(delivery_job.id, adapter=FakeDeliveryAdapter()) is True
    db_session.expire_all()
    assert db_session.get(ChannelEvent, early.event_id).status == "processed"
    assert db_session.get(Message, processed.outbound_message.id).delivery_status == "failed"
    reconciled_job = db_session.get(ConversationJob, delivery_job.id)
    assert reconciled_job.status == "dead_letter"
    assert reconciled_job.last_error_code == "provider_delivery_failed"


def test_failure_after_inbound_is_recoverable_without_duplicate_message(
    client, db_session, monkeypatch
) -> None:
    _token, company, channel, _agent = _setup(client, db_session)
    inbound = _inbound(channel["id"], 1, _message_without_faq_match())

    def fail_once(*args, **kwargs):
        raise RuntimeError("falha interna simulada")

    monkeypatch.setattr(ai_engine, "run_for_agent", fail_once)
    with pytest.raises(RuntimeError, match="simulada"):
        process_inbound_message(db_session, company, inbound)
    assert db_session.scalar(select(func.count()).select_from(Message)) == 1

    monkeypatch.setattr(
        ai_engine,
        "run_for_agent",
        lambda *args, **kwargs: AIEngineResult(
            answer="Resposta recuperada.",
            needs_human=False,
            sources=[],
            warnings=[],
        ),
    )
    recovered = process_inbound_message(db_session, company, inbound)
    assert recovered.action == ProcessingAction.AI_RESPONSE_PENDING
    assert recovered.inbound_message.external_message_id == "message-1"
    assert recovered.outbound_message.content == "Resposta recuperada."
    assert db_session.scalar(select(func.count()).select_from(Message)) == 2


def test_pipeline_persists_context_truncated_warning(client, db_session, monkeypatch) -> None:
    from app.core.config import get_settings

    token, company, channel, _agent = _setup(client, db_session)
    knowledge_base = db_session.scalar(select(KnowledgeBase).where(KnowledgeBase.name == "Geral"))
    assert client.post(
        f"/api/v1/knowledge/bases/{knowledge_base.id}/faqs",
        json={"question": "Como funciona a garantia?", "answer": "Garantia " * 450},
        headers=_auth(token),
    ).status_code == 201
    monkeypatch.setattr(get_settings(), "ai_context_max_characters", 6_000)
    provider = FakeChatProvider()
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: provider)

    result = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Como funciona a garantia?")
    )

    assert len(provider.calls) == 1
    assert "context_truncated:evidence" in result.outbound_message.warning_codes
    db_session.expire_all()
    persisted = db_session.get(Message, result.outbound_message.id)
    assert "context_truncated:evidence" in persisted.warning_codes


def _offer_pending(client, db_session, monkeypatch):
    token, company, channel, agent = _setup(client, db_session)
    monkeypatch.setattr(ai_engine, "get_ai_provider", lambda: FakeChatProvider())
    offer = process_inbound_message(
        db_session, company, _inbound(channel["id"], 1, "Vocês entregam na Lua?")
    )
    assert "human_offer_pending" in offer.outbound_message.warning_codes
    return company, channel


def test_pipeline_delegates_human_offer_to_planner_in_llm_mode(
    client, db_session, monkeypatch
) -> None:
    import json as _json

    from app.agent_runtime import planner as planner_module
    from app.conversations import pipeline
    from app.core.config import get_settings

    company, channel = _offer_pending(client, db_session, monkeypatch)
    calls = []

    class Router:
        def chat(self, messages, *, response_format=None):
            calls.append(messages)
            return AICompletion(
                content=_json.dumps({"route": "human_offer_reply", "confidence": 0.9,
                                     "human_offer_reply": "accept"}),
                provider="fake", model="router", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(get_settings(), "agent_router", "llm")
    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: Router())
    forbidden = lambda _m: (_ for _ in ()).throw(AssertionError("regex do pipeline"))  # noqa: E731
    monkeypatch.setattr(pipeline, "_confirms_human_offer", forbidden)
    monkeypatch.setattr(pipeline, "_declines_human_offer", forbidden)

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 2, "sim"))

    assert len(calls) == 1
    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message.warning_codes == [
        "human_offer_accepted", "router:human_offer_reply", "router_source:llm"
    ]


def test_pipeline_keeps_regex_offer_handling_in_deterministic_mode(
    client, db_session, monkeypatch
) -> None:
    from app.conversations import pipeline

    company, channel = _offer_pending(client, db_session, monkeypatch)
    monkeypatch.setattr(
        pipeline, "run_agent_turn",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("runtime não roda")),
    )

    result = process_inbound_message(db_session, company, _inbound(channel["id"], 2, "pode sim"))

    assert result.action == ProcessingAction.WAITING_HUMAN
    assert result.outbound_message.warning_codes == ["human_offer_accepted"]
