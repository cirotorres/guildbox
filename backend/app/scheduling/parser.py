"""Parser determinístico de mensagens do Scheduling Core."""

import re
import unicodedata
from datetime import date, timedelta

from app.scheduling import extractor as appointment_extractor
from app.scheduling import policy
from app.scheduling import slots as slot_selector
from app.scheduling.types import AppointmentExtraction

WEEKDAYS = {
    "segunda": 0,
    "segunda feira": 0,
    "terca": 1,
    "terca feira": 1,
    "quarta": 2,
    "quarta feira": 2,
    "quinta": 3,
    "quinta feira": 3,
    "sexta": 4,
    "sexta feira": 4,
    "sabado": 5,
    "domingo": 6,
}

CONFIRM_TERMS = (
    "sim",
    "confirmo",
    "confirmar",
    "pode confirmar",
    "pode marcar",
    "pode prosseguir",
    "pode seguir",
    "pode continuar",
    "prosseguir",
    "fechado",
    "ok",
    "certo",
)

LIGHT_TOUCH_TERMS = (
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
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
    "obrigado",
    "obrigada",
    "obg",
    "legal",
    "bacana",
    "massa",
    "show",
    "valeu",
    "vlw",
)

LIGHT_TOUCH_PREFIXES = (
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

LIGHT_TOUCH_SUFFIXES = (
    "tudo bem",
    "td bem",
    "tudo bom",
    "td bom",
    "como vai",
)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())
    value = "".join(
        character for character in value if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", value).strip()


def normalize_words(value: str) -> str:
    value = "".join(character if character.isalnum() else " " for character in value)
    return " ".join(value.split())


def extract_appointment_data(
    message: str,
    normalized: str,
    today: date,
) -> AppointmentExtraction:
    """Extrai campos operacionais, enriquecendo com extractor LLM opcional."""
    suggestion = appointment_extractor.extract_appointment_parameters(
        message,
        today=today,
    )
    suggestion_text = appointment_extractor.suggestion_to_text(suggestion)
    if suggestion_text:
        normalized = normalize(f"{normalized} {suggestion_text}")
    return AppointmentExtraction(
        normalized=normalized,
        looks_like_operation=policy.looks_like_scheduling_operation(normalized),
        target_date=extract_date(normalized, today),
        preferred_time=extract_time(normalized),
        preferred_period=extract_period(normalized),
        selected_index=extract_option_index(normalized),
        is_cancel=is_cancel(normalized),
        is_confirmation=is_confirmation(normalized),
        is_light_touch=is_light_touch(normalized),
        suggestion_source="llm_extractor" if suggestion is not None else None,
    )


def extract_date(normalized: str, today: date) -> date | None:
    if "amanha" in normalized:
        return today + timedelta(days=1)
    if "hoje" in normalized:
        return today
    match = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", normalized)
    if match:
        day = int(match.group(1))
        month = int(match.group(2))
        year = int(match.group(3) or today.year)
        if year < 100:
            year += 2000
        parsed = date(year, month, day)
        if parsed < today and match.group(3) is None:
            parsed = date(year + 1, month, day)
        return parsed
    day_match = re.search(r"\bdia\s+(\d{1,2})\b", normalized)
    if day_match:
        parsed = _date_from_day_of_month(int(day_match.group(1)), today)
        if parsed is not None:
            return parsed
    for label, weekday in WEEKDAYS.items():
        if re.search(rf"\b{label}\b", normalized) and not re.search(
            rf"\b{label}\s+opcao\b",
            normalized,
        ):
            days = (weekday - today.weekday()) % 7
            return today + timedelta(days=days or 7)
    return None


def extract_time(normalized: str) -> str | None:
    match = re.search(
        r"\b([01]?\d|2[0-3])\s*(?::|h|hora|horas)\s*([0-5]\d)?\b",
        normalized,
    )
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    return f"{hour:02d}:{minute:02d}"


def extract_period(normalized: str) -> str | None:
    for label in slot_selector.PERIODS:
        if re.search(rf"\b{label}\b", normalized):
            return label
    return None


def extract_option_index(normalized: str) -> int | None:
    words = {
        "primeira": 0,
        "primeiro": 0,
        "segunda": 1,
        "segundo": 1,
        "terceira": 2,
        "terceiro": 2,
    }
    for word, index in words.items():
        if word in normalized:
            return index
    match = re.search(r"\b([1-9])\b", normalized)
    return int(match.group(1)) - 1 if match else None


def is_confirmation(normalized: str) -> bool:
    return any(term == normalized or term in normalized for term in CONFIRM_TERMS)


def is_light_touch(normalized: str) -> bool:
    normalized = normalize_words(normalized)
    if normalized in LIGHT_TOUCH_TERMS:
        return True
    return any(
        normalized == f"{prefix} {suffix}"
        for prefix in LIGHT_TOUCH_PREFIXES
        for suffix in LIGHT_TOUCH_SUFFIXES
    )


def is_cancel(normalized: str) -> bool:
    cancel_patterns = (
        r"\bcancel(ar|a|ei|e)?\b",
        r"\bdesist(ir|o|i)?\b",
        r"\bnao quero mais\b",
        r"\bnão quero mais\b",
        r"\bnao vou agendar\b",
        r"\bnão vou agendar\b",
        r"\bnao quero agendar\b",
        r"\bnão quero agendar\b",
        r"\bnao quero continuar\s+(com\s+)?(o\s+)?agendamento\b",
        r"\bnão quero continuar\s+(com\s+)?(o\s+)?agendamento\b",
        r"\bdeixa (pra|para) la\b",
        r"\besquece\b",
        r"\bmudando de assunto\b",
        r"\bquero falar de outra coisa\b",
    )
    return any(re.search(pattern, normalized) for pattern in cancel_patterns)


def _date_from_day_of_month(day: int, today: date) -> date | None:
    for month_offset in range(0, 13):
        month = today.month + month_offset
        year = today.year + (month - 1) // 12
        month = ((month - 1) % 12) + 1
        try:
            parsed = date(year, month, day)
        except ValueError:
            continue
        if parsed >= today:
            return parsed
    return None
