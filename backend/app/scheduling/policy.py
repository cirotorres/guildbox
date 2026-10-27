"""Políticas de entrada e proteção do Scheduling Core.

Este módulo não consulta banco nem cria reservas. Ele apenas decide se uma
mensagem deve ser tratada como operação de agenda e centraliza textos de
guardrail usados fora do motor conversacional.
"""

import re
import unicodedata

from app.agent_runtime.intents import AgentIntent, detect_intent

APPOINTMENT_DISABLED_MESSAGE = (
    "No momento não posso realizar agendamentos por aqui. "
    "Vou chamar atendimento humano para fazer isso com você."
)

APPOINTMENT_CAPABILITY_GUARDRAIL_MESSAGE = (
    "Consigo te ajudar com o agendamento, mas preciso confirmar alguns dados "
    "antes de consultar a agenda real. Pode me dizer o serviço desejado e a data?"
)

APPOINTMENT_AI_GUARDRAIL_MESSAGE = (
    "Consigo te ajudar com o agendamento, mas essa operação precisa passar pela "
    "agenda real antes de eu confirmar qualquer horário. Para seguir com "
    "segurança, me diga o serviço desejado e a data."
)


def normalize_text(value: str) -> str:
    """Normaliza texto para decisões determinísticas de agenda."""
    normalized = unicodedata.normalize("NFKD", value.lower())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def looks_like_scheduling_request(message: str) -> bool:
    """Detecta pedido inicial de agenda sem criar rascunho nem consultar banco."""
    normalized = normalize_text(message)
    return looks_like_scheduling_operation(normalized)


def is_scheduling_info_only(message: str) -> bool:
    """Detecta pergunta informativa sobre agenda, sem abrir fluxo transacional."""
    return _is_info_only(normalize_text(message))


def looks_like_scheduling_operation(normalized: str) -> bool:
    """Retorna True somente para intenção operacional de marcar/reservar horário."""
    if _is_info_only(normalized):
        return False

    if detect_intent(normalized) == AgentIntent.BUSINESS_INFO_QUESTION:
        return False

    if detect_intent(normalized) == AgentIntent.APPOINTMENT_CREATE_REQUEST:
        return True

    operation_patterns = (
        r"\b(gostaria|quero|queria|preciso|posso|pode|consegue|consigo)\b"
        r".*\b(agendar|agendamento|marcar|reservar|reserva|horario)\b",
        r"\b(realizar|fazer)\s+(um\s+)?(?:(novo|outro)\s+)?agendamento\b",
        r"\b(deixar|separar|guardar)\s+(um\s+)?horario\b",
        r"\b(d[aá]|da|tem)\s+para\s+(marcar|agendar|reservar)\b",
        r"\btem\s+como\s+(marcar|agendar|reservar)\b",
        r"\bdia\s+\d{1,2}\b.*\b(\d{1,2})\s?(h|hora|horas|:\d{2})\b",
        r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b.*\b(\d{1,2})\s?(h|hora|horas|:\d{2})\b",
        r"\b(hoje|amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo)\b"
        r".*\b(\d{1,2})\s?(h|hora|horas|:\d{2})\b",
    )
    return any(re.search(pattern, normalized) for pattern in operation_patterns)


def is_appointment_status_question(normalized: str) -> bool:
    """Detecta consulta sobre reserva já existente."""
    return detect_intent(normalized) == AgentIntent.APPOINTMENT_STATUS_QUESTION


def _is_info_only(normalized: str) -> bool:
    info_only_patterns = (
        r"\b(trabalham|trabalha|funciona|atendem|atende)\s+com\s+agendamento\b",
        r"\bpor\s+ordem\s+de\s+chegada\b",
        r"\bprecisa\s+agendar\b",
        r"\bcomo\s+funciona\s+(o\s+)?agendamento\b",
    )
    return any(re.search(pattern, normalized) for pattern in info_only_patterns)
