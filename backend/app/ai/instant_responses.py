"""Respostas operacionais que dispensam chamada ao modelo (roteador determinístico)."""

from app.agent_runtime import replies
from app.agent_runtime.intents import AgentIntent, detect_intent
from app.agents.models import Agent

_SOCIAL_KIND_BY_INTENT = {
    AgentIntent.GREETING: "greeting",
    AgentIntent.AGENT_IDENTITY_QUESTION: "identity",
    AgentIntent.THANKS: "thanks",
    AgentIntent.FAREWELL: "farewell",
    AgentIntent.ACKNOWLEDGEMENT: "acknowledgement",
    AgentIntent.CLARIFICATION_REQUEST: "clarification_request",
}


def answer_if_instant(agent: Agent, message: str) -> str | None:
    kind = _SOCIAL_KIND_BY_INTENT.get(detect_intent(message))
    return replies.social_reply(kind, agent) if kind else None
