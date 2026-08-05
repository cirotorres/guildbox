"""Roteamento determinístico de intenção antes das capabilities.

Este módulo é deliberadamente simples e auditável. Futuramente pode ganhar um
classificador leve opcional, mas a saída pública deve continuar sendo
`AgentIntent` para manter o runtime estável.
"""

import re
import unicodedata
from enum import StrEnum


class AgentIntent(StrEnum):
    GREETING = "greeting"
    THANKS = "thanks"
    FAREWELL = "farewell"
    ACKNOWLEDGEMENT = "acknowledgement"
    CLARIFICATION_REQUEST = "clarification_request"
    CLARIFICATION_REQUIRED = "clarification_required"
    AGENT_IDENTITY_QUESTION = "agent_identity_question"
    BUSINESS_INFO_QUESTION = "business_info_question"
    APPOINTMENT_INFO_QUESTION = "appointment_info_question"
    APPOINTMENT_CREATE_REQUEST = "appointment_create_request"
    APPOINTMENT_STATUS_QUESTION = "appointment_status_question"
    APPOINTMENT_AMBIGUOUS = "appointment_ambiguous"
    HUMAN_REQUEST = "human_request"
    GENERAL = "general"


GREETING_TERMS = (
    "oi",
    "oii",
    "oiii",
    "ola",
    "opa",
    "e ai",
    "eai",
    "iai",
    "eaew",
    "salve",
    "bom dia",
    "boa tarde",
    "boa noite",
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
    "como voce esta",
    "como vc esta",
)
GREETING_PREFIXES = (
    "oi",
    "oii",
    "oiii",
    "ola",
    "opa",
    "e ai",
    "eai",
    "iai",
    "salve",
    "bom dia",
    "boa tarde",
    "boa noite",
)
GREETING_SUFFIXES = (
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
)
THANKS_TERMS = (
    "obrigado",
    "obrigada",
    "obrigadao",
    "muito obrigado",
    "muito obrigada",
    "obg",
    "brigado",
    "brigada",
    "valeu",
    "vlw",
    "show obrigado",
    "show obrigada",
)
FAREWELL_TERMS = (
    "tchau",
    "xau",
    "ate logo",
    "ate mais",
    "ate depois",
    "falou",
    "flw",
    "vou nessa",
    "tchau ate mais",
    "tchau ate logo",
    "tenha um bom dia",
    "tenha uma boa tarde",
    "tenha uma boa noite",
)
ACKNOWLEDGEMENT_TERMS = (
    "ok",
    "okay",
    "ta",
    "ta bom",
    "ta certo",
    "tá certo",
    "certo",
    "beleza",
    "blz",
    "perfeito",
    "legal",
    "bacana",
    "massa",
    "show",
    "combinado",
    "entendi",
    "tranquilo",
    "nao precisa",
    "nao precisa nao",
    "sem necessidade",
)
CLARIFICATION_PATTERNS = (
    r"\bnao\s+entendi\b",
    r"\bnao\s+compreendi\b",
    r"\bnao\s+ficou\s+claro\b",
    r"\bcomo\s+assim\b",
    r"\bpode\s+explicar\b",
    r"\bexplica\s+melhor\b",
    r"\bme\s+explica\s+melhor\b",
)
APPOINTMENT_CREATE_PATTERNS = (
    r"\bquero\s+(agendar|marcar|reservar)\b",
    r"\bqueria\s+(agendar|marcar|reservar|fazer um (?:(outro|novo)\s+)?agendamento)\b",
    r"\bqueria\s+fazer\s+.*\bagendamento\b",
    r"\bgostaria\s+(de\s+)?(agendar|marcar|reservar)\b",
    r"\bgostaria\s+(de\s+)?(realizar|fazer)\s+(um\s+)?(?:(outro|novo)\s+)?agendamento\b",
    r"\bquero\s+fazer\s+(um\s+)?(?:(outro|novo)\s+)?agendamento\b",
    r"\bpreciso\s+(agendar|marcar|reservar)\b",
    r"\bpreciso\s+(realizar|fazer)\s+(um\s+)?(?:(outro|novo)\s+)?agendamento\b",
    r"\bpode\s+(agendar|marcar|reservar)\b",
    r"\bconsegue\s+(agendar|marcar|reservar)\b",
    r"\bconsegue\s+fazer\s+(um\s+)?agendamento\b",
    r"\bconsigo\s+agendar\b",
    r"\bposso\s+(agendar|marcar|reservar)\b",
    r"\bposso\s+fazer\s+(uma\s+)?reserva\b",
    r"\bposso\s+fazer\s+(um\s+)?(?:(outro|novo)\s+)?agendamento\b",
    r"\bfaz(er)?\s+(um\s+)?agendamento\s+para\s+mim\b",
    r"\breservar\s+(um\s+)?horario\b",
    r"\bmarcar\s+(um\s+)?horario\b",
    r"\bquero\s+(um\s+)?horario\b",
)
APPOINTMENT_STATUS_PATTERNS = (
    r"\b(meu|minha)\s+(agendamento|horario|reserva)\b",
    r"\b(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
    r"\bquais\s+(agendamentos|horarios|reservas)\s+(eu\s+)?tenho\b",
    r"\bquais\s+(os\s+)?que\s+eu\s+tenho\s+(ja\s+)?agendad[oa]s?\b",
    r"\btenho\s+(algum\s+)?(agendamento|horario|reserva)\b",
    r"\bver\s+(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
    r"\blistar\s+(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
    r"\btudo\s+certo\s+com\s+(meu|minha)\s+(agendamento|horario|reserva)\b",
    r"\b(deu|esta|ta)\s+certo\s+(meu|minha)\s+(agendamento|horario|reserva)\b",
    r"\b(confirmado|marcado)\s+(meu|minha)\s+(agendamento|horario|reserva)\b",
    r"\bcancel(ar|a|ei|e)?\s+(meu|minha)\s+(agendamento|horario|reserva)\b",
    r"\b(meu|minha)\s+(agendamento|horario|reserva)\b.*\bcancel(ar|a|ei|e)?\b",
)
APPOINTMENT_INFO_PATTERNS = (
    r"\btrabalham\s+com\s+agendamento\b",
    r"\btrabalha\s+com\s+agendamento\b",
    r"\bfunciona\s+(por\s+)?agendamento\b",
    r"\bcomo\s+funciona\s+(o\s+)?agendamento\b",
    r"\bprecisa\s+agendar\b",
    r"\bpreciso\s+agendar\s+para\b",
    r"\bpor\s+ordem\s+de\s+chegada\b",
    r"\bhorario\s+marcado\b",
    r"\batendem\s+com\s+hora\s+marcada\b",
    r"\batendem\s+por\s+agendamento\b",
    r"\bvoces\s+agendam\b",
    r"\bvcs\s+agendam\b",
)
BUSINESS_INFO_PATTERNS = (
    r"\bhorario\s+(de\s+)?(funcionamento|atendimento)\b",
    r"\b(funcionamento|atendimento)\b.*\bhorario\b",
    r"\b(que|qual|quais|saber|informar|me\s+dizer)\b.*\bhorario\b.*\b(funcionamento|atendimento)\b",
    r"\b(que|qual|quais|saber|informar|me\s+dizer)\b.*\b(funcionamento|atendimento)\b",
    r"\b(abrem|abre|fecham|fecha|ficam\s+abertos|fica\s+aberto)\b",
    r"\bendereco\b",
    r"\blocalizacao\b",
    r"\bonde\s+(fica|voces\s+ficam|atendem|atende)\b",
    r"\bformas?\s+de\s+pagamento\b",
    r"\baceitam\s+(pix|cartao|dinheiro)\b",
)
APPOINTMENT_AMBIGUOUS_TERMS = (
    "agenda",
    "agendamento",
    "horario",
    "horarios",
    "vaga",
)
HUMAN_PATTERNS = (
    r"\b(falar|conversar)\s+com\s+(um\s+|uma\s+)?(humano|atendente|pessoa|alguem)\b",
    r"\bchamar\s+(um\s+|uma\s+)?(humano|atendente|pessoa)\b",
    r"\bquero\s+(um\s+|uma\s+)?(humano|atendente|pessoa)\b",
    r"\batendimento\s+humano\b",
)
AGENT_IDENTITY_PATTERNS = (
    r"\bvoce\s+e\s+(um\s+|uma\s+)?(agente|assistente|atendente)?\s*(virtual|robo|bot|ia)\b",
    r"\bvc\s+e\s+(um\s+|uma\s+)?(agente|assistente|atendente)?\s*(virtual|robo|bot|ia)\b",
    r"\bvoce\s+e\s+(um\s+|uma\s+)?ser\s+humano\b",
    r"\bvc\s+e\s+(um\s+|uma\s+)?ser\s+humano\b",
    r"\bvoce\s+e\s+(humano|ia|robo|bot)\s+ou\s+(um\s+|uma\s+)?(humano|ia|robo|bot|ser\s+humano)\b",
    r"\bvc\s+e\s+(humano|ia|robo|bot)\s+ou\s+(um\s+|uma\s+)?(humano|ia|robo|bot|ser\s+humano)\b",
    r"\bestou\s+falando\s+com\s+(uma\s+)?(pessoa|humano|ser\s+humano|robo|bot|ia)\b",
    r"\be\s+(pessoa|humano|robo|bot|ia)\b",
    r"\bvoce\s+e\s+humano\b",
    r"\bvc\s+e\s+humano\b",
)
SOCIAL_CONTINUATION_PATTERNS = (
    r"\bmas\b",
    r"\bporem\b",
    r"\bso\s+que\b",
    r"\bainda\b",
    r"\btambem\b",
    r"\baproveitando\b",
    r"\bna\s+verdade\b",
    r"\be\s+(quero|queria|gostaria|preciso|posso|pode|consegue)\b",
)
LOW_RISK_SHORT_CIRCUIT_INTENTS = {
    AgentIntent.GREETING,
    AgentIntent.THANKS,
    AgentIntent.FAREWELL,
    AgentIntent.ACKNOWLEDGEMENT,
    AgentIntent.CLARIFICATION_REQUEST,
}


def detect_intent(message: str) -> AgentIntent:
    normalized = normalize_message(message)
    if _matches_any(normalized, HUMAN_PATTERNS):
        return AgentIntent.HUMAN_REQUEST
    if _matches_any(normalized, AGENT_IDENTITY_PATTERNS):
        return AgentIntent.AGENT_IDENTITY_QUESTION
    if _matches_any(normalized, BUSINESS_INFO_PATTERNS):
        return AgentIntent.BUSINESS_INFO_QUESTION
    if _matches_any(normalized, APPOINTMENT_STATUS_PATTERNS):
        return AgentIntent.APPOINTMENT_STATUS_QUESTION
    if _matches_any(normalized, APPOINTMENT_CREATE_PATTERNS):
        return AgentIntent.APPOINTMENT_CREATE_REQUEST
    if _matches_any(normalized, APPOINTMENT_INFO_PATTERNS):
        return AgentIntent.APPOINTMENT_INFO_QUESTION
    if any(re.search(rf"\b{term}\b", normalized) for term in APPOINTMENT_AMBIGUOUS_TERMS):
        return AgentIntent.APPOINTMENT_AMBIGUOUS
    if _is_greeting(normalized) and can_short_circuit_low_risk_intent(
        normalized,
        AgentIntent.GREETING,
    ):
        return AgentIntent.GREETING
    if _is_thanks(normalized) and can_short_circuit_low_risk_intent(
        normalized,
        AgentIntent.THANKS,
    ):
        return AgentIntent.THANKS
    if normalized in FAREWELL_TERMS and can_short_circuit_low_risk_intent(
        normalized,
        AgentIntent.FAREWELL,
    ):
        return AgentIntent.FAREWELL
    if normalized in ACKNOWLEDGEMENT_TERMS and can_short_circuit_low_risk_intent(
        normalized,
        AgentIntent.ACKNOWLEDGEMENT,
    ):
        return AgentIntent.ACKNOWLEDGEMENT
    if _matches_any(normalized, CLARIFICATION_PATTERNS) and can_short_circuit_low_risk_intent(
        normalized,
        AgentIntent.CLARIFICATION_REQUEST,
    ):
        return AgentIntent.CLARIFICATION_REQUEST
    return AgentIntent.GENERAL


def can_short_circuit_low_risk_intent(
    message_or_normalized: str,
    intent: AgentIntent,
) -> bool:
    """Permite atalho social somente quando ele domina a mensagem inteira."""
    if intent not in LOW_RISK_SHORT_CIRCUIT_INTENTS:
        return False
    normalized = normalize_message(message_or_normalized)
    if not normalized:
        return False
    if _matches_any(normalized, SOCIAL_CONTINUATION_PATTERNS):
        return False
    return len(normalized.split()) <= 5


def normalize_message(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.strip().lower())
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = "".join(character if character.isalnum() else " " for character in value)
    return " ".join(value.split())


def _is_greeting(normalized: str) -> bool:
    if normalized in GREETING_TERMS:
        return True
    remaining = f" {normalized} "
    for term in sorted(GREETING_TERMS, key=len, reverse=True):
        remaining = remaining.replace(f" {term} ", " ")
    if not remaining.strip():
        return True
    return any(
        normalized == f"{prefix} {suffix}"
        for prefix in GREETING_PREFIXES
        for suffix in GREETING_SUFFIXES
    )


def _matches_any(normalized: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_thanks(normalized: str) -> bool:
    if normalized in THANKS_TERMS:
        return True
    words = normalized.split()
    if len(words) <= 5 and any(term in words for term in ("obrigado", "obrigada", "obg")):
        return True
    return False
