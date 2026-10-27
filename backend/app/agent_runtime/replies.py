"""Respostas fixas do Funcionário Virtual em um só lugar (spec 0008).

Textos usados pelo roteador determinístico, pelo pipeline e pelo executor do
planner. Mudar um texto aqui muda todos os caminhos.
"""

from typing import Any

HUMAN_HANDOFF_MESSAGE = "Certo, vou chamar um atendente humano para continuar com você."
HUMAN_OFFER_DECLINED_MESSAGE = (
    "Tudo bem, não vou chamar um atendente humano agora. "
    "Se precisar de algo, continuo por aqui."
)
CLARIFICATION_MESSAGE = (
    "Só para eu não entender errado: você quer fazer uma ação, "
    "como agendar ou falar com um atendente, ou quer tirar uma dúvida?"
)
# Falha do planner (emenda E5 da 0009): resposta segura, sem modelo nem ação.
# A instrução final casa com HUMAN_PATTERNS, que roda antes do planner.
PLANNER_FAILURE_MESSAGE = (
    "Desculpe, tive um problema para entender sua mensagem agora. Pode escrever "
    'de novo com outras palavras? Se preferir, é só dizer "quero falar com um '
    'atendente".'
)
EMPTY_MESSAGE_REPLY = (
    "Recebi sua mensagem, mas não consegui ver nenhum texto. "
    "Pode me escrever o que você precisa?"
)

APPOINTMENT_DISABLED_MESSAGE = (
    "No momento não posso realizar agendamentos por aqui. "
    "Vou chamar atendimento humano para fazer isso com você."
)
# Playground: a rota de agenda não reserva nada fora de uma conversa real.
APPOINTMENT_AI_GUARDRAIL_MESSAGE = (
    "Consigo te ajudar com o agendamento, mas essa operação precisa passar pela "
    "agenda real antes de eu confirmar qualquer horário. Para seguir com "
    "segurança, me diga o serviço desejado e a data."
)

SOCIAL_KINDS = (
    "greeting",
    "thanks",
    "farewell",
    "acknowledgement",
    "identity",
    "clarification_request",
)


def social_reply(kind: str, agent: Any) -> str:
    """Resposta social por `social_kind`; tipo desconhecido vira saudação."""
    if kind == "identity":
        return (
            f"Sim. Meu nome é {agent.name} e sou um assistente virtual, não humano. "
            "Fui configurado para tirar dúvidas e te auxiliar da melhor forma com "
            "as informações disponíveis da empresa. Se eu não conseguir resolver "
            "com segurança, posso chamar um atendente humano para continuar."
        )
    if kind == "thanks":
        return "Eu que agradeço! Se precisar de mais alguma coisa, estou por aqui."
    if kind == "farewell":
        return "Até mais! Quando precisar, é só me chamar por aqui."
    if kind == "acknowledgement":
        return "Perfeito. Se precisar de algo, estou por aqui."
    if kind == "clarification_request":
        return (
            "Claro — posso explicar melhor. Me diga qual ponto ficou confuso "
            "para eu te ajudar direitinho."
        )
    return f"Olá! Tudo bem? Eu sou {agent.name}. Como posso te ajudar hoje?"
