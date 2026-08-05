"""Fachada pública do Scheduling Core.

O restante do GuildBox deve conversar com este módulo quando precisar decidir
ou executar agenda conversacional. A implementação atual ainda vive em
`conversation.py`, mas fica atrás desta fronteira para facilitar adapters e
precificação por capability no futuro.
"""

import uuid

from sqlalchemy.orm import Session

from app.agent_runtime.intents import AgentIntent
from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.scheduling import conversation, policy, repository
from app.scheduling import drafts as draft_session
from app.scheduling.types import SchedulingConversationResult


def looks_like_scheduling_request(message: str) -> bool:
    """Detecta se a mensagem deve ficar protegida pela agenda transacional."""
    return policy.looks_like_scheduling_request(message)


def has_active_draft(
    db: Session,
    company: Company,
    conversation: Conversation,
) -> bool:
    """Informa se existe sessão de agenda aberta para esta conversa."""
    return draft_session.get_active(db, company, conversation) is not None


def list_schedulable_services_for_agent(
    db: Session,
    company: Company,
    agent: Agent,
) -> list:
    """Lista serviços agendáveis visíveis para o Agent."""
    services = repository.list_schedulable_services_for_agent(db, company.id, agent.id)
    return repository.deduplicate_schedulable_services_by_name(db, company.id, services)


def handle_conversation_message(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation_id: uuid.UUID | None = None,
    conversation_obj: Conversation | None = None,
    inbound_message: Message,
    agent: Agent,
    intent: AgentIntent | None = None,
) -> SchedulingConversationResult | None:
    """Executa o fluxo conversacional de agenda para uma conversa GuildBox.

    `conversation_obj` é o caminho atual. `conversation_id` fica reservado para
    adapters futuros que possam resolver a conversa por outro contrato.
    """
    if conversation_obj is None:
        if conversation_id is None:
            raise ValueError("conversation_obj ou conversation_id deve ser informado.")
        conversation_obj = db.get(Conversation, conversation_id)
        if conversation_obj is None:
            raise ValueError("Conversa não encontrada para executar agenda.")

    return conversation.try_handle_scheduling_message(
        db,
        company,
        customer=customer,
        conversation=conversation_obj,
        inbound_message=inbound_message,
        agent=agent,
        intent=intent,
    )
