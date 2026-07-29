"""Extractor opcional de parâmetros de agenda por modelo pequeno.

Este módulo não cria reservas, não consulta slots e não responde ao cliente.
Ele apenas transforma linguagem natural em uma sugestão estruturada que o motor
determinístico de agenda pode validar ou ignorar.
"""

import json
from dataclasses import dataclass
from datetime import date

from app.ai.provider import (
    AIProviderError,
    build_appointment_extractor_provider,
)
from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class AppointmentExtractionSuggestion:
    action: str
    service_text: str | None = None
    date_text: str | None = None
    time_text: str | None = None
    period: str | None = None
    professional_text: str | None = None
    no_professional_preference: bool = False
    confirmation: bool = False
    cancel: bool = False
    confidence: float = 0.0


def extract_appointment_parameters(
    message: str,
    *,
    today: date,
    settings: Settings | None = None,
) -> AppointmentExtractionSuggestion | None:
    """Extrai parâmetros conversacionais quando o extractor estiver habilitado."""
    current_settings = settings or get_settings()
    if not current_settings.appointment_extractor_enabled:
        return None
    if not message.strip():
        return None

    try:
        completion = build_appointment_extractor_provider(current_settings).complete(
            _extractor_prompt(message, today)
        )
        payload = json.loads(_strip_code_fence(completion.content))
    except (AIProviderError, ValueError, TypeError, json.JSONDecodeError):
        return None

    suggestion = _parse_payload(payload)
    if suggestion is None:
        return None
    if suggestion.confidence < current_settings.appointment_extractor_confidence_threshold:
        return None
    return suggestion


def suggestion_to_text(suggestion: AppointmentExtractionSuggestion | None) -> str:
    """Converte campos extraídos em texto auxiliar para o parser determinístico."""
    if suggestion is None:
        return ""
    parts = [
        suggestion.service_text,
        suggestion.date_text,
        suggestion.time_text,
        suggestion.period,
        suggestion.professional_text,
    ]
    if suggestion.no_professional_preference:
        parts.append("sem preferencia por profissional")
    if suggestion.confirmation:
        parts.append("pode confirmar")
    if suggestion.cancel:
        parts.append("nao quero mais")
    return " ".join(part.strip() for part in parts if part and part.strip())


def _parse_payload(payload: object) -> AppointmentExtractionSuggestion | None:
    if not isinstance(payload, dict):
        return None

    action = _optional_string(payload.get("action")) or "unknown"
    if action not in {"create", "status", "cancel", "change", "unknown"}:
        return None

    confidence = payload.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, int | float):
        return None

    period = _optional_string(payload.get("period"))
    if period not in {None, "manha", "tarde", "noite"}:
        period = None

    return AppointmentExtractionSuggestion(
        action=action,
        service_text=_optional_string(payload.get("service_text")),
        date_text=_optional_string(payload.get("date_text")),
        time_text=_optional_string(payload.get("time_text")),
        period=period,
        professional_text=_optional_string(payload.get("professional_text")),
        no_professional_preference=bool(payload.get("no_professional_preference")),
        confirmation=bool(payload.get("confirmation")),
        cancel=bool(payload.get("cancel")),
        confidence=float(confidence),
    )


def _optional_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned[:160] if cleaned else None


def _extractor_prompt(message: str, today: date) -> str:
    return f"""Extraia parâmetros de agendamento para o GuildBox.

Responda somente JSON válido, sem markdown, neste formato:
{{
  "action": "create|status|cancel|change|unknown",
  "service_text": string|null,
  "date_text": string|null,
  "time_text": string|null,
  "period": "manha|tarde|noite"|null,
  "professional_text": string|null,
  "no_professional_preference": boolean,
  "confirmation": boolean,
  "cancel": boolean,
  "confidence": 0.0
}}

Regras:
- Hoje é {today.isoformat()}.
- Não responda ao cliente.
- Não confirme, não crie e não altere agendamentos.
- Extraia somente o que está explícito ou fortemente implícito na mensagem.
- Para "depois do almoço" use period "tarde".
- Para "qualquer profissional" ou "sem preferência", use no_professional_preference true.
- Se a mensagem só pergunta como funciona a agenda, use action "unknown".
- Se estiver em dúvida, use confidence baixo.

Mensagem:
{json.dumps(message[:1000], ensure_ascii=False)}
"""


def _strip_code_fence(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = stripped.removeprefix("```json").removeprefix("```").strip()
        if stripped.endswith("```"):
            stripped = stripped.removesuffix("```").strip()
    return stripped
