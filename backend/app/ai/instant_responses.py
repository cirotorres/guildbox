"""Respostas operacionais que dispensam chamada ao modelo."""

from app.agent_runtime.intents import AgentIntent, detect_intent
from app.agents.models import Agent


def answer_if_instant(agent: Agent, message: str) -> str | None:
    intent = detect_intent(message)
    if intent == AgentIntent.GREETING:
        return (
            f"Olá! Tudo bem? Eu sou {agent.name}. "
            "Como posso te ajudar hoje?"
        )
    if intent == AgentIntent.AGENT_IDENTITY_QUESTION:
        return (
            f"Sim. Meu nome é {agent.name} e sou um assistente virtual, não humano. "
            "Fui configurado para tirar dúvidas e te auxiliar da melhor forma com "
            "as informações disponíveis da empresa. Se eu não conseguir resolver "
            "com segurança, posso chamar um atendente humano para continuar."
        )
    if intent == AgentIntent.THANKS:
        return "Eu que agradeço! Se precisar de mais alguma coisa, estou por aqui."
    if intent == AgentIntent.FAREWELL:
        return "Até mais! Quando precisar, é só me chamar por aqui."
    if intent == AgentIntent.ACKNOWLEDGEMENT:
        return "Perfeito. Se precisar de algo, estou por aqui."
    if intent == AgentIntent.CLARIFICATION_REQUEST:
        return (
            "Claro — posso explicar melhor. Me diga qual ponto ficou confuso "
            "para eu te ajudar direitinho."
        )
    return None
