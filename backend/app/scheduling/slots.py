"""Seleção e serialização de slots disponíveis do Scheduling Core."""

import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from app.scheduling.schemas import AvailableSlot

PERIODS = {
    "manha": (0, 12),
    "tarde": (12, 18),
    "noite": (18, 24),
}

PERIOD_LABELS = {
    "manha": "Pela manhã",
    "tarde": "À tarde",
    "noite": "À noite",
}


def presentable_slots(slots: list[AvailableSlot], data: dict) -> list[AvailableSlot]:
    """Escolhe poucos slots para exibir, alternando turnos e profissionais."""
    if data.get("preferred_period"):
        return _diverse_slots(slots, limit=4)

    by_period: dict[str, list[AvailableSlot]] = {period: [] for period in PERIODS}
    for slot in slots:
        period = slot_period(slot.starts_at, slot.timezone)
        if period is not None:
            by_period[period].append(slot)

    selected: list[AvailableSlot] = []
    per_period_limit = 2 if not data.get("preferred_professional_name") else 3
    for period in ("manha", "tarde", "noite"):
        selected.extend(_diverse_slots(by_period[period], limit=per_period_limit))

    return selected[:6] or slots[:4]


def select_matching_slot(data: dict, slots: list[AvailableSlot]) -> AvailableSlot | None:
    """Seleciona automaticamente quando horário/profissional tornam a opção única."""
    preferred_time = data.get("preferred_time")
    preferred_professional = data.get("preferred_professional_name")
    if not preferred_time:
        return None
    matches = []
    for slot in slots:
        local = slot.starts_at.astimezone(ZoneInfo(slot.timezone))
        if local.strftime("%H:%M") != preferred_time:
            continue
        if (
            preferred_professional
            and normalize_text(slot.professional_name) != preferred_professional
        ):
            continue
        matches.append(slot)
    if preferred_time and not preferred_professional and matches:
        return matches[0]
    return matches[0] if len(matches) == 1 else None


def filter_slots(slots: list[AvailableSlot], data: dict) -> list[AvailableSlot]:
    """Aplica preferências já coletadas no rascunho aos slots reais."""
    preferred_professional = data.get("preferred_professional_name")
    preferred_period = data.get("preferred_period")
    filtered = slots
    if preferred_professional:
        filtered = [
            slot
            for slot in filtered
            if normalize_text(slot.professional_name) == preferred_professional
        ]
    if preferred_period:
        start_hour, end_hour = PERIODS[preferred_period]
        filtered = [
            slot
            for slot in filtered
            if start_hour
            <= slot.starts_at.astimezone(ZoneInfo(slot.timezone)).hour
            < end_hour
        ]
    return filtered


def slot_to_data(slot: AvailableSlot) -> dict:
    """Serializa um slot ofertado para ser salvo no AppointmentDraft."""
    return {
        "professional_id": str(slot.professional_id),
        "professional_name": slot.professional_name,
        "starts_at": slot.starts_at.isoformat(),
        "ends_at": slot.ends_at.isoformat(),
        "timezone": slot.timezone,
        "duration_minutes": slot.duration_minutes,
    }


def slot_period(starts_at: datetime, timezone: str) -> str | None:
    hour = starts_at.astimezone(ZoneInfo(timezone)).hour
    for period, (start_hour, end_hour) in PERIODS.items():
        if start_hour <= hour < end_hour:
            return period
    return None


def _diverse_slots(slots: list[AvailableSlot], *, limit: int) -> list[AvailableSlot]:
    """Seleciona slots alternando profissionais para evitar viés visual."""
    if limit <= 0:
        return []
    by_professional: dict[str, list[AvailableSlot]] = {}
    for slot in slots:
        by_professional.setdefault(slot.professional_name, []).append(slot)

    selected: list[AvailableSlot] = []
    while len(selected) < limit:
        added = False
        for name in sorted(by_professional):
            professional_slots = by_professional[name]
            if not professional_slots:
                continue
            selected.append(professional_slots.pop(0))
            added = True
            if len(selected) >= limit:
                break
        if not added:
            break
    return sorted(selected, key=lambda slot: (slot.starts_at, slot.professional_name))


def normalize_text(value: str) -> str:
    """Normaliza texto para comparar nomes (sem acento, minúsculo, espaços simples)."""
    normalized = unicodedata.normalize("NFKD", value.lower())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()
