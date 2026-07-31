"""Orquestra uma resposta do Agent sem conhecer entrega por canal."""

from sqlalchemy.orm import Session

from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnContext,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.intent_classifier import classify_intent
from app.agent_runtime.intents import AgentIntent
from app.agent_runtime.scheduling import AppointmentCapability
from app.agents.models import Agent
from app.ai import engine as ai_engine
from app.ai.models import AIUsageOrigin
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message


def run_agent_turn(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    history: list[dict[str, str]],
) -> AgentTurnResult:
    """Executa as capabilities habilitadas do Agent e retorna uma resposta.

    Ordem atual:
    1. agenda conversacional, somente quando `agent.appointments_enabled`;
    2. motor geral de IA/RAG.

    Novas skills devem entrar aqui mantendo contrato determinístico: nenhuma
    skill deve persistir mensagem outbound nem enviar pelo canal diretamente.
    """
    context = AgentTurnContext(
        db=db,
        company=company,
        customer=customer,
        conversation=conversation,
        inbound_message=inbound_message,
        agent=agent,
        history=history,
        intent=classify_intent(inbound_message.content),
    )
    if context.intent == AgentIntent.HUMAN_REQUEST:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer="Certo, vou chamar um atendente humano para continuar com você.",
            needs_human=True,
            capability=AgentCapabilityKind.AI,
            warnings=["human_requested"],
        )
    for capability in _deterministic_capabilities():
        result = capability.handle(context)
        if result is not None:
            return result
    if context.intent == AgentIntent.CLARIFICATION_REQUIRED:
        return AgentTurnResult(
            kind=AgentTurnKind.AI_RESPONSE,
            answer=(
                "Só para eu não entender errado: você quer fazer uma ação, "
                "como agendar ou falar com um atendente, ou quer tirar uma dúvida?"
            ),
            needs_human=False,
            capability=AgentCapabilityKind.AI,
            warnings=["intent_clarification_required"],
        )

    return _run_ai_turn(context)


def _deterministic_capabilities() -> tuple[AppointmentCapability, ...]:
    return (AppointmentCapability(),)


def _run_ai_turn(context: AgentTurnContext) -> AgentTurnResult:
    ai_result = ai_engine.run_for_agent(
        context.db,
        context.company,
        context.agent,
        context.inbound_message.content,
        history=context.history,
        usage_origin=AIUsageOrigin.CONVERSATION,
        conversation_id=context.conversation.id,
        inbound_message_id=context.inbound_message.id,
    )
    return AgentTurnResult(
        kind=(
            AgentTurnKind.WAITING_HUMAN
            if ai_result.needs_human
            else AgentTurnKind.AI_RESPONSE
        ),
        answer=ai_result.answer,
        needs_human=ai_result.needs_human,
        capability=AgentCapabilityKind.AI,
        warnings=ai_result.warnings,
        sources=[source.model_dump(mode="json") for source in ai_result.sources],
        usage_record_id=ai_result.usage_record_id,
        ai_called=True,
    )
