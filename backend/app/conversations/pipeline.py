"""Pipeline interno de uma mensagem normalizada, ainda sem adapter externo."""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from unicodedata import normalize

from sqlalchemy.orm import Session

from app.agent_runtime import AgentTurnKind, run_agent_turn
from app.agents import repository as agent_repository
from app.agents.availability import is_available
from app.agents.models import Agent, AgentStatus, OutsideHoursBehavior
from app.ai import usage as ai_usage
from app.channels import repository as channel_repository
from app.companies.models import Company
from app.conversations import outbox, service
from app.conversations.models import (
    Conversation,
    ConversationJob,
    ConversationStatus,
    Customer,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    MessageSenderType,
)
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError


class ProcessingAction(StrEnum):
    DUPLICATE = "duplicate"
    PROCESSING_DEFERRED = "processing_deferred"
    AI_RESPONSE_PENDING = "ai_response_pending"
    WAITING_HUMAN = "waiting_human"
    HUMAN_ACTIVE = "human_active"
    OUTSIDE_HOURS_IGNORED = "outside_hours_ignored"
    OUTSIDE_HOURS_AUTO_REPLY = "outside_hours_auto_reply"
    AGENT_PAUSED = "agent_paused"
    APPOINTMENT_RESPONSE_PENDING = "appointment_response_pending"


@dataclass(frozen=True)
class NormalizedInboundMessage:
    channel_id: uuid.UUID
    provider: str
    external_customer_id: str
    external_conversation_id: str
    external_message_id: str
    content: str
    external_customer_username: str | None = None
    customer_display_name: str | None = None
    occurred_at: datetime | None = None


@dataclass(frozen=True)
class ProcessingResult:
    action: ProcessingAction
    customer: Customer
    conversation: Conversation
    inbound_message: Message
    outbound_message: Message | None = None
    ai_called: bool = False
    channel_message_sent: bool = False


@dataclass(frozen=True)
class InboundAcceptance:
    """Entrada persistida e enfileirada, ainda sem executar IA."""

    customer: Customer
    conversation: Conversation
    inbound_message: Message
    processing_job: ConversationJob
    duplicate_message: bool


class OperationalChannelUnavailableError(DomainError):
    status_code = 409


def accept_inbound_message(
    db: Session,
    company: Company,
    inbound: NormalizedInboundMessage,
) -> InboundAcceptance:
    """Persiste a entrada e seu job durável sem executar o pipeline pesado."""
    channel = channel_repository.get_for_company(db, company.id, inbound.channel_id)
    if channel is None:
        raise NotFoundError("Canal não encontrado.")
    if not channel.is_active:
        raise OperationalChannelUnavailableError("O canal está inativo.")

    agent = agent_repository.get_active_for_channel(db, company.id, channel.id)
    if agent is None:
        raise OperationalChannelUnavailableError(
            "Não existe Funcionário Virtual ativo neste canal."
        )
    customer = service.upsert_external_customer(
        db,
        company,
        provider=inbound.provider,
        external_customer_id=inbound.external_customer_id,
        external_username=inbound.external_customer_username,
        display_name=inbound.customer_display_name,
    )
    conversation = service.open_external_conversation(
        db,
        company,
        customer_id=customer.id,
        channel_id=channel.id,
        agent_id=agent.id,
        provider=inbound.provider,
        external_conversation_id=inbound.external_conversation_id,
    )
    if conversation.agent_id != agent.id:
        raise OperationalChannelUnavailableError(
            "A conversa pertence a outro Funcionário Virtual e exige revisão humana."
        )
    existing = service.find_external_message(
        db,
        company,
        conversation.id,
        provider=inbound.provider,
        external_message_id=inbound.external_message_id,
    )
    if existing is None and conversation.status == ConversationStatus.CLOSED:
        conversation = service.reopen_from_inbound(db, company, conversation.id)
    inbound_message = existing
    if inbound_message is None:
        inbound_message = service.append_message(
            db,
            company,
            conversation.id,
            direction=MessageDirection.INBOUND,
            sender_type=MessageSenderType.CUSTOMER,
            content=inbound.content,
            delivery_status=MessageDeliveryStatus.RECEIVED,
            external_provider=inbound.provider,
            external_message_id=inbound.external_message_id,
            occurred_at=inbound.occurred_at,
        )
    job = outbox.enqueue_processing(
        db, company_id=company.id, inbound_message_id=inbound_message.id
    )
    return InboundAcceptance(
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        processing_job=job,
        duplicate_message=existing is not None,
    )


def process_inbound_message(
    db: Session,
    company: Company,
    inbound: NormalizedInboundMessage,
) -> ProcessingResult:
    """Persiste e responde internamente; nunca chama adapters de Channel."""
    channel = channel_repository.get_for_company(db, company.id, inbound.channel_id)
    if channel is None:
        raise NotFoundError("Canal não encontrado.")
    if not channel.is_active:
        raise OperationalChannelUnavailableError("O canal está inativo.")

    agent = agent_repository.get_active_for_channel(db, company.id, channel.id)
    if agent is None:
        raise OperationalChannelUnavailableError(
            "Não existe Funcionário Virtual ativo neste canal."
        )

    customer = service.upsert_external_customer(
        db,
        company,
        provider=inbound.provider,
        external_customer_id=inbound.external_customer_id,
        external_username=inbound.external_customer_username,
        display_name=inbound.customer_display_name,
    )
    conversation = service.open_external_conversation(
        db,
        company,
        customer_id=customer.id,
        channel_id=channel.id,
        agent_id=agent.id,
        provider=inbound.provider,
        external_conversation_id=inbound.external_conversation_id,
    )
    if conversation.agent_id != agent.id:
        raise OperationalChannelUnavailableError(
            "A conversa pertence a outro Funcionário Virtual e exige revisão humana."
        )
    existing_message = service.find_external_message(
        db,
        company,
        conversation.id,
        provider=inbound.provider,
        external_message_id=inbound.external_message_id,
    )
    existing_reply = (
        service.find_automated_reply(db, company, conversation.id, existing_message.id)
        if existing_message is not None
        else None
    )
    if existing_message is not None and (
        existing_message.automation_completed_at is not None
        or existing_reply is not None
        or conversation.status == ConversationStatus.CLOSED
    ):
        return ProcessingResult(
            action=ProcessingAction.DUPLICATE,
            customer=customer,
            conversation=conversation,
            inbound_message=existing_message,
            outbound_message=existing_reply,
        )
    if conversation.status == ConversationStatus.CLOSED:
        conversation = service.reopen_from_inbound(db, company, conversation.id)

    previous_status = conversation.status
    inbound_message = existing_message
    if inbound_message is None:
        inbound_message = service.append_message(
            db,
            company,
            conversation.id,
            direction=MessageDirection.INBOUND,
            sender_type=MessageSenderType.CUSTOMER,
            content=inbound.content,
            delivery_status=MessageDeliveryStatus.RECEIVED,
            external_provider=inbound.provider,
            external_message_id=inbound.external_message_id,
            occurred_at=inbound.occurred_at,
        )

    settings = get_settings()
    claimed = service.claim_ai_processing(
        db,
        company,
        conversation.id,
        inbound_message.id,
        lease_seconds=settings.ai_conversation_processing_lease_seconds,
    )
    if claimed is None:
        outbox.enqueue_processing(db, company_id=company.id, inbound_message_id=inbound_message.id)
        return ProcessingResult(
            action=ProcessingAction.PROCESSING_DEFERRED,
            customer=customer,
            conversation=conversation,
            inbound_message=inbound_message,
        )

    try:
        result = _process_claimed_message(
            db,
            company,
            customer,
            claimed,
            inbound_message,
            agent,
            previous_status,
            inbound.occurred_at,
        )
        completed = service.mark_automation_completed(db, inbound_message, result.action.value)
        return replace(result, inbound_message=completed)
    finally:
        service.release_ai_processing(db, company, conversation.id, inbound_message.id)


def _process_claimed_message(
    db: Session,
    company: Company,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    previous_status: ConversationStatus,
    occurred_at: datetime | None,
) -> ProcessingResult:
    if previous_status == ConversationStatus.HUMAN_ACTIVE:
        return ProcessingResult(
            action=ProcessingAction.HUMAN_ACTIVE,
            customer=customer,
            conversation=conversation,
            inbound_message=inbound_message,
        )
    if previous_status == ConversationStatus.WAITING_HUMAN:
        return ProcessingResult(
            action=ProcessingAction.WAITING_HUMAN,
            customer=customer,
            conversation=conversation,
            inbound_message=inbound_message,
        )
    if service.has_pending_human_offer(db, company, conversation):
        if _confirms_human_offer(inbound_message.content):
            outbound = service.append_message(
                db,
                company,
                conversation.id,
                direction=MessageDirection.OUTBOUND,
                sender_type=MessageSenderType.AGENT,
                in_reply_to_message_id=inbound_message.id,
                content="Certo, vou chamar um atendente humano para continuar com você.",
                delivery_status=MessageDeliveryStatus.PENDING,
                needs_human=True,
                warning_codes=["human_offer_accepted"],
            )
            outbox.enqueue_delivery(db, company_id=company.id, outbound_message_id=outbound.id)
            return ProcessingResult(
                action=ProcessingAction.WAITING_HUMAN,
                customer=customer,
                conversation=service.get_conversation(db, company, conversation.id),
                inbound_message=inbound_message,
                outbound_message=outbound,
            )
        if _declines_human_offer(inbound_message.content):
            outbound = service.append_message(
                db,
                company,
                conversation.id,
                direction=MessageDirection.OUTBOUND,
                sender_type=MessageSenderType.AGENT,
                in_reply_to_message_id=inbound_message.id,
                content=(
                    "Tudo bem, não vou chamar um atendente humano agora. "
                    "Se precisar de algo, continuo por aqui."
                ),
                delivery_status=MessageDeliveryStatus.PENDING,
                needs_human=False,
                warning_codes=["human_offer_declined"],
            )
            outbox.enqueue_delivery(db, company_id=company.id, outbound_message_id=outbound.id)
            return ProcessingResult(
                action=ProcessingAction.AI_RESPONSE_PENDING,
                customer=customer,
                conversation=service.get_conversation(db, company, conversation.id),
                inbound_message=inbound_message,
                outbound_message=outbound,
            )

    if not is_available(agent, occurred_at):
        return _outside_hours_result(db, company, customer, conversation, inbound_message, agent)

    settings = get_settings()
    history = service.context_history(
        db,
        conversation,
        current_message_id=inbound_message.id,
        limit=settings.ai_conversation_history_max_messages,
    )
    result = run_agent_turn(
        db,
        company,
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        agent=agent,
        history=history,
    )
    outbound = service.append_message(
        db,
        company,
        conversation.id,
        direction=MessageDirection.OUTBOUND,
        sender_type=MessageSenderType.AGENT,
        in_reply_to_message_id=inbound_message.id,
        content=result.answer,
        delivery_status=MessageDeliveryStatus.PENDING,
        needs_human=result.needs_human,
        warning_codes=result.warnings,
        ai_sources=result.sources,
    )
    if result.usage_record_id is not None:
        ai_usage.link_outbound_message(db, result.usage_record_id, outbound.id)
    outbox.enqueue_delivery(db, company_id=company.id, outbound_message_id=outbound.id)
    return ProcessingResult(
        action=(
            _processing_action_from_agent_turn(result.kind)
        ),
        customer=customer,
        conversation=service.get_conversation(db, company, conversation.id),
        inbound_message=inbound_message,
        outbound_message=outbound,
        ai_called=result.ai_called,
    )


def _processing_action_from_agent_turn(kind: AgentTurnKind) -> ProcessingAction:
    if kind == AgentTurnKind.WAITING_HUMAN:
        return ProcessingAction.WAITING_HUMAN
    if kind == AgentTurnKind.APPOINTMENT_RESPONSE:
        return ProcessingAction.APPOINTMENT_RESPONSE_PENDING
    return ProcessingAction.AI_RESPONSE_PENDING


def _confirms_human_offer(message: str) -> bool:
    return _clean_short_reply(message) in {
        "sim",
        "pode",
        "pode sim",
        "por favor",
        "chame",
        "chama",
        "chamar",
        "pode chamar",
        "pode chamar sim",
        "quero",
        "quero sim",
        "quero atendimento humano",
        "quero falar com atendente",
    }


def _declines_human_offer(message: str) -> bool:
    return _clean_short_reply(message) in {
        "nao",
        "nao precisa",
        "nao precisa nao",
        "nao quero",
        "nao chame",
        "nao chamar",
        "sem necessidade",
        "deixa",
        "deixa pra la",
        "obrigado nao",
        "obrigada nao",
    }


def _clean_short_reply(message: str) -> str:
    folded = normalize("NFKD", message.casefold()).encode("ascii", "ignore").decode()
    return " ".join(
        "".join(character if character.isalnum() else " " for character in folded).split()
    )


def _outside_hours_result(
    db: Session,
    company: Company,
    customer: Customer,
    conversation: Conversation,
    inbound: Message,
    agent: Agent,
) -> ProcessingResult:
    behavior = OutsideHoursBehavior(agent.outside_hours_behavior)
    if behavior == OutsideHoursBehavior.IGNORE_MESSAGES:
        return ProcessingResult(
            ProcessingAction.OUTSIDE_HOURS_IGNORED,
            customer,
            conversation,
            inbound,
        )
    if behavior == OutsideHoursBehavior.AUTOMATIC_REPLY:
        outbound = service.append_message(
            db,
            company,
            conversation.id,
            direction=MessageDirection.OUTBOUND,
            sender_type=MessageSenderType.AGENT,
            in_reply_to_message_id=inbound.id,
            content=agent.outside_hours_message or "Atendimento indisponível no momento.",
            delivery_status=MessageDeliveryStatus.PENDING,
        )
        outbox.enqueue_delivery(db, company_id=company.id, outbound_message_id=outbound.id)
        return ProcessingResult(
            ProcessingAction.OUTSIDE_HOURS_AUTO_REPLY,
            customer,
            conversation,
            inbound,
            outbound_message=outbound,
        )

    agent.status = AgentStatus.PAUSED
    db.commit()
    conversation = service.request_handoff(
        db,
        company,
        conversation.id,
        "Funcionário Virtual pausado automaticamente fora do horário.",
    )
    return ProcessingResult(
        ProcessingAction.AGENT_PAUSED,
        customer,
        conversation,
        inbound,
    )
