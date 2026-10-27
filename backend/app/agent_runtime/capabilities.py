"""Contratos internos para capabilities do Funcionário Virtual.

Capabilities são ações determinísticas ou semi-determinísticas que podem
responder antes do LLM geral. Elas não enviam mensagens por canal e não devem
persistir outbound; retornam apenas um resultado lógico para o runtime.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from sqlalchemy.orm import Session

from app.agent_runtime.intents import AgentIntent
from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message

if TYPE_CHECKING:
    from app.agent_runtime.planner import PlannerDecision


class AgentCapabilityKind(StrEnum):
    APPOINTMENT = "appointment"
    AI = "ai"


class AgentTurnKind(StrEnum):
    """Resultado lógico de um turno do Agent.

    A enum é deliberadamente menor que as ações do pipeline de conversas. Aqui
    só existem resultados produzidos pelo próprio Agent; duplicidade, horário
    indisponível, humano ativo e entrega pertencem a outras camadas.
    """

    AI_RESPONSE = "ai_response"
    WAITING_HUMAN = "waiting_human"
    APPOINTMENT_RESPONSE = "appointment_response"


@dataclass(frozen=True)
class AgentTurnContext:
    db: Session
    company: Company
    customer: Customer
    conversation: Conversation
    inbound_message: Message
    agent: Agent
    history: list[dict[str, str]]
    intent: AgentIntent
    # Decisão do planner quando AGENT_ROUTER=llm (spec 0008); None no determinístico.
    planner: "PlannerDecision | None" = None


@dataclass(frozen=True)
class AgentTurnResult:
    kind: AgentTurnKind
    answer: str
    needs_human: bool
    capability: AgentCapabilityKind
    warnings: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    usage_record_id: object | None = None
    ai_called: bool = False


class AgentCapability(Protocol):
    kind: AgentCapabilityKind

    def handle(self, context: AgentTurnContext) -> AgentTurnResult | None:
        """Tenta responder ao turno.

        Retorne `None` quando a capability não se aplica e o runtime deve tentar
        a próxima capability.
        """
