"""Resolução de entidades conversacionais do Scheduling Core."""

from dataclasses import dataclass
from datetime import datetime

from app.knowledge.models import CatalogItem, Knowledge, ServiceDetails
from app.scheduling import parser
from app.scheduling import slots as slot_selector
from app.scheduling.types import AppointmentExtraction


@dataclass(frozen=True)
class EntityResolution:
    data: dict
    service_matched: bool = False
    professional_matched: bool = False
    option_selected: bool = False
    selection_context_changed: bool = False
    selected_by_offer: dict | str | None = None


def apply_extraction(
    data: dict,
    *,
    normalized: str,
    extraction: AppointmentExtraction,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> EntityResolution:
    """Aplica entidades reconhecidas no rascunho sem persistir nada."""
    data = dict(data)
    selection_context_changed = False
    service_match = match_service(normalized, services)
    if service_match is not None:
        knowledge, _, _ = service_match
        service_id = str(knowledge.id)
        if data.get("service_id") != service_id:
            selection_context_changed = True
            data.pop("offered_slots", None)
        data["service_id"] = service_id
        data["service_name"] = knowledge.name or "Servico"

    target_date = extraction.target_date
    if target_date is not None:
        target_date_value = target_date.isoformat()
        if data.get("target_date") != target_date_value:
            selection_context_changed = True
            data.pop("offered_slots", None)
        data["target_date"] = target_date_value

    preferred_time = extraction.preferred_time
    if preferred_time is not None:
        if data.get("preferred_time") != preferred_time:
            selection_context_changed = True
        data["preferred_time"] = preferred_time

    preferred_period = extraction.preferred_period
    if preferred_period is not None:
        if data.get("preferred_period") != preferred_period:
            selection_context_changed = True
        data["preferred_period"] = preferred_period
    elif preferred_time is not None:
        if data.get("preferred_period") is not None:
            selection_context_changed = True
        data.pop("preferred_period", None)

    professional_name = extract_professional_name(
        normalized,
        data.get("offered_slots") or [],
    )
    if professional_name is not None:
        if data.get("preferred_professional_name") != professional_name:
            selection_context_changed = True
        data["preferred_professional_name"] = professional_name

    if selection_context_changed:
        data.pop("selected_slot", None)

    selected_by_offer = None
    selected_index = extraction.selected_index
    if selected_index is not None:
        offered = data.get("offered_slots") or []
        if 0 <= selected_index < len(offered):
            data["selected_slot"] = offered[selected_index]
    elif data.get("offered_slots"):
        selected_by_offer = select_offered_slot(
            normalized,
            data["offered_slots"],
            data.get("preferred_time"),
            data.get("preferred_period"),
        )
        if selected_by_offer is not None and selected_by_offer != "ambiguous":
            data["selected_slot"] = selected_by_offer

    return EntityResolution(
        data=data,
        service_matched=service_match is not None,
        professional_matched=professional_name is not None,
        option_selected=selected_index is not None or selected_by_offer is not None,
        selection_context_changed=selection_context_changed,
        selected_by_offer=selected_by_offer,
    )


def match_service(
    normalized: str,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> tuple[Knowledge, CatalogItem, ServiceDetails] | None:
    matches = [
        row
        for row in services
        if row[0].name and parser.normalize(row[0].name) in normalized
    ]
    if len(matches) == 1:
        return matches[0]
    token_matches = []
    words = set(normalized.split())
    for row in services:
        name = row[0].name or ""
        service_words = {
            word for word in parser.normalize(name).split() if len(word) >= 4
        }
        if service_words and service_words & words:
            token_matches.append(row)
    return token_matches[0] if len(token_matches) == 1 else None


def select_offered_slot(
    normalized: str,
    offered: list[dict],
    preferred_time: str | None,
    preferred_period: str | None,
) -> dict | str | None:
    matches = [
        slot
        for slot in offered
        if parser.normalize(slot.get("professional_name", "")) in normalized
    ]
    if preferred_period is not None:
        period_matches = [
            slot
            for slot in (matches or offered)
            if slot_selector.slot_period(
                datetime.fromisoformat(slot["starts_at"]),
                slot["timezone"],
            )
            == preferred_period
        ]
        if len(period_matches) == 1:
            return period_matches[0]
        if period_matches:
            matches = period_matches
    if preferred_time is not None:
        timed_matches = [
            slot
            for slot in (matches or offered)
            if datetime.fromisoformat(slot["starts_at"]).strftime("%H:%M")
            == preferred_time
        ]
        if len(timed_matches) == 1:
            return timed_matches[0]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1 and preferred_time is None:
        return "ambiguous"
    return None


def extract_professional_name(normalized: str, offered: list[dict]) -> str | None:
    for slot in offered:
        name = parser.normalize(slot.get("professional_name", ""))
        if name and name in normalized:
            return name
    return None
