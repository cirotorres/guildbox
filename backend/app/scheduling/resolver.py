"""Resolução de entidades conversacionais do Scheduling Core."""

from dataclasses import dataclass
from datetime import datetime

from app.knowledge.models import CatalogItem, Knowledge, ServiceDetails
from app.scheduling import parser
from app.scheduling import slots as slot_selector
from app.scheduling.types import AppointmentExtraction

_SERVICE_STOP_WORDS = {
    "a",
    "agendar",
    "agendamento",
    "ao",
    "as",
    "com",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "eu",
    "fazer",
    "marcar",
    "me",
    "o",
    "os",
    "para",
    "por",
    "quero",
    "queria",
    "servico",
    "um",
    "uma",
}
_SERVICE_MATCH_MIN_SCORE = 0.50
_SERVICE_MATCH_MIN_MARGIN = 0.04


@dataclass(frozen=True)
class EntityResolution:
    data: dict
    service_matched: bool = False
    service_mentioned: bool = False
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
    service_match = _service_from_candidate_selection(
        data,
        extraction.selected_index,
        services,
    ) or match_service(normalized, services)
    if service_match is not None:
        knowledge, _, _ = service_match
        service_id = str(knowledge.id)
        # Escolher o serviço pela primeira vez não invalida o que já foi ofertado.
        if data.get("service_id") not in (None, service_id):
            selection_context_changed = True
            data.pop("offered_slots", None)
        data["service_id"] = service_id
        data["service_name"] = knowledge.name or "Servico"
        data.pop("service_candidates", None)
    else:
        service_candidates = _service_candidates(normalized, services)
        if service_candidates:
            data["service_candidates"] = service_candidates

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
        service_mentioned=bool(data.get("service_candidates")),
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
    if len(token_matches) == 1:
        return token_matches[0]

    ranked = _rank_services_by_natural_text(normalized, services)
    if not ranked:
        return None
    if len(_services_covering_all_terms(normalized, services)) > 1:
        return None
    best_score, best = ranked[0]
    second_score = ranked[1][0] if len(ranked) > 1 else 0.0
    if (
        best_score >= _SERVICE_MATCH_MIN_SCORE
        and best_score - second_score >= _SERVICE_MATCH_MIN_MARGIN
    ):
        return best
    return None


def _rank_services_by_natural_text(
    normalized: str,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> list[tuple[float, tuple[Knowledge, CatalogItem, ServiceDetails]]]:
    query_tokens = _meaningful_tokens(normalized)
    if not query_tokens:
        return []

    ranked = [
        (_service_score(query_tokens, row), row)
        for row in services
    ]
    return [
        (score, row)
        for score, row in sorted(ranked, key=lambda item: item[0], reverse=True)
        if score > 0
    ]


def _service_candidates(
    normalized: str,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> list[dict]:
    ranked = _rank_services_by_natural_text(normalized, services)
    if not ranked or ranked[0][0] < _SERVICE_MATCH_MIN_SCORE:
        return []
    best_score = ranked[0][0]
    covering = _services_covering_all_terms(normalized, services)
    close_matches = [
        row
        for score, row in ranked[:5]
        if best_score - score <= max(_SERVICE_MATCH_MIN_MARGIN, 0.08)
        or (len(covering) > 1 and row in covering)
    ]
    if len(close_matches) <= 1:
        return []
    return [
        {
            "service_id": str(knowledge.id),
            "service_name": knowledge.name or "Servico",
        }
        for knowledge, _, _ in close_matches
    ]


def _services_covering_all_terms(
    normalized: str,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> list[tuple[Knowledge, CatalogItem, ServiceDetails]]:
    """Serviços cujos campos, somados, contêm todos os termos do cliente.

    Mais de um serviço assim é ambiguidade real, mesmo que um deles tenha o
    melhor campo isolado: a escolha fica com o cliente.
    """
    query_tokens = _meaningful_tokens(normalized)
    if not query_tokens:
        return []
    covering = []
    for row in services:
        knowledge, item, _ = row
        service_tokens: set[str] = set()
        for value in (
            knowledge.name,
            getattr(item, "category", None),
            getattr(item, "description", None),
            getattr(item, "notes", None),
        ):
            service_tokens |= _meaningful_tokens(parser.normalize(value or ""))
        if query_tokens <= service_tokens:
            covering.append(row)
    return covering


def _service_from_candidate_selection(
    data: dict,
    selected_index: int | None,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> tuple[Knowledge, CatalogItem, ServiceDetails] | None:
    if selected_index is None:
        return None
    candidates = data.get("service_candidates") or []
    if not isinstance(candidates, list) or not (0 <= selected_index < len(candidates)):
        return None
    raw_id = candidates[selected_index].get("service_id")
    for row in services:
        if str(row[0].id) == raw_id:
            return row
    return None


def _service_score(
    query_tokens: set[str],
    row: tuple[Knowledge, CatalogItem, ServiceDetails],
) -> float:
    knowledge, item, _ = row
    field_scores = [
        _field_score(query_tokens, knowledge.name, weight=1.00),
        _field_score(query_tokens, getattr(item, "category", None), weight=0.85),
        _field_score(query_tokens, getattr(item, "description", None), weight=0.78),
        _field_score(query_tokens, getattr(item, "notes", None), weight=0.60),
    ]
    return min(1.0, max(field_scores, default=0.0))


def _field_score(query_tokens: set[str], value: str | None, *, weight: float) -> float:
    field_tokens = _meaningful_tokens(parser.normalize(value or ""))
    if not field_tokens:
        return 0.0
    overlap = query_tokens & field_tokens
    if not overlap:
        return 0.0
    query_coverage = len(overlap) / len(query_tokens)
    field_compactness = len(overlap) / len(field_tokens)
    return (query_coverage * weight) + (field_compactness * 0.12)


def _meaningful_tokens(normalized: str) -> set[str]:
    return {
        word
        for word in parser.normalize_words(normalized).split()
        if len(word) >= 3 and word not in _SERVICE_STOP_WORDS
    }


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
