"""Fluxo conversacional determinístico para criação de agendamentos."""

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.core.exceptions import DomainError, NotFoundError
from app.knowledge.models import CatalogItem, Knowledge, ServiceDetails
from app.scheduling import repository
from app.scheduling.models import AppointmentDraft, AppointmentDraftStatus
from app.scheduling.schemas import AppointmentCreateCommand, AvailableSlot
from app.scheduling.service import (
    AppointmentConflictError,
    create_confirmed_appointment,
    list_available_slots,
)


@dataclass(frozen=True)
class SchedulingConversationResult:
    answer: str
    needs_human: bool = False
    warnings: list[str] | None = None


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

INTENT_TERMS = (
    "agendar",
    "agenda",
    "agendamento",
    "marcar",
    "marca um horario",
    "marcar um horario",
    "reservar",
    "reservar horario",
)
CONFIRM_TERMS = (
    "sim",
    "confirmo",
    "confirmar",
    "pode confirmar",
    "pode marcar",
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


def try_handle_scheduling_message(
    db: Session,
    company: Company,
    *,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
) -> SchedulingConversationResult | None:
    """Retorna uma resposta de agenda ou None para seguir para IA geral."""
    draft = repository.get_active_draft_for_conversation(
        db, company.id, conversation.id
    )
    draft_existed = draft is not None
    normalized = _normalize(inbound_message.content)
    if draft is None and not _looks_like_scheduling(normalized):
        return None

    services = repository.list_schedulable_services_for_agent(db, company.id, agent.id)
    if not services:
        return SchedulingConversationResult(
            "Ainda não tenho serviços agendáveis configurados para marcar horários. "
            "Vou solicitar atendimento humano para continuar.",
            needs_human=True,
            warnings=["appointment_no_services"],
        )

    now = datetime.now(ZoneInfo(agent.timezone))
    if draft is None:
        draft = AppointmentDraft(
            company_id=company.id,
            conversation_id=conversation.id,
            customer_id=customer.id,
            agent_id=agent.id,
            status=AppointmentDraftStatus.COLLECTING,
            collected_data={},
            last_message_id=inbound_message.id,
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        db.add(draft)
        db.flush()

    if _is_cancel(normalized):
        draft.status = AppointmentDraftStatus.CANCELLED
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(
            "Tudo bem, cancelei essa tentativa de agendamento. "
            "Quando quiser, posso começar de novo."
        )

    if _is_light_touch(normalized):
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(
            _active_draft_reminder_text(draft.collected_data or {})
        )

    data = dict(draft.collected_data or {})
    selection_context_changed = False
    service_match = _match_service(normalized, services)
    if service_match is not None:
        knowledge, _, _ = service_match
        service_id = str(knowledge.id)
        if data.get("service_id") != service_id:
            selection_context_changed = True
            data.pop("offered_slots", None)
        data["service_id"] = service_id
        data["service_name"] = knowledge.name or "Servico"

    target_date = _extract_date(normalized, now.date())
    if target_date is not None:
        target_date_value = target_date.isoformat()
        if data.get("target_date") != target_date_value:
            selection_context_changed = True
            data.pop("offered_slots", None)
        data["target_date"] = target_date_value

    preferred_time = _extract_time(normalized)
    if preferred_time is not None:
        if data.get("preferred_time") != preferred_time:
            selection_context_changed = True
        data["preferred_time"] = preferred_time

    preferred_period = _extract_period(normalized)
    if preferred_period is not None:
        if data.get("preferred_period") != preferred_period:
            selection_context_changed = True
        data["preferred_period"] = preferred_period
    elif preferred_time is not None:
        if data.get("preferred_period") is not None:
            selection_context_changed = True
        data.pop("preferred_period", None)

    professional_name = _extract_professional_name(normalized, data.get("offered_slots") or [])
    if professional_name is not None:
        if data.get("preferred_professional_name") != professional_name:
            selection_context_changed = True
        data["preferred_professional_name"] = professional_name

    if selection_context_changed:
        data.pop("selected_slot", None)

    selected_index = _extract_option_index(normalized)
    selected_by_offer = None
    if selected_index is not None:
        offered = data.get("offered_slots") or []
        if 0 <= selected_index < len(offered):
            data["selected_slot"] = offered[selected_index]
    elif data.get("offered_slots"):
        selected_by_offer = _select_offered_slot(
            normalized,
            data["offered_slots"],
            data.get("preferred_time"),
            data.get("preferred_period"),
        )
        if selected_by_offer is not None and selected_by_offer != "ambiguous":
            data["selected_slot"] = selected_by_offer

    continues_scheduling = any(
        (
            _looks_like_scheduling(normalized),
            service_match is not None,
            target_date is not None,
            preferred_time is not None,
            preferred_period is not None,
            professional_name is not None,
            selected_index is not None,
            selected_by_offer is not None,
            _is_confirmation(normalized),
        )
    )
    if draft_existed and not continues_scheduling:
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(_off_topic_draft_text(data))

    if draft.status == AppointmentDraftStatus.AWAITING_CONFIRMATION:
        if _is_confirmation(normalized):
            return _confirm_appointment(
                db,
                company,
                customer,
                conversation,
                inbound_message,
                agent,
                draft,
                data,
            )
        if "selected_slot" in data and not _is_confirmation(normalized):
            draft.collected_data = data
            draft.last_message_id = inbound_message.id
            db.commit()
            return SchedulingConversationResult(_confirmation_text(data))

    missing = _missing_fields(data)
    if missing:
        draft.status = AppointmentDraftStatus.COLLECTING
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(_question_for_missing(missing, services))

    if data.get("selected_slot"):
        draft.status = AppointmentDraftStatus.AWAITING_CONFIRMATION
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(_confirmation_text(data))

    try:
        slots = _candidate_slots(db, company, data)
    except (DomainError, NotFoundError):
        draft.status = AppointmentDraftStatus.HANDOFF
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(
            "Não consegui validar esse serviço ou profissional agora. "
            "Vou solicitar atendimento humano para continuar.",
            needs_human=True,
            warnings=["appointment_invalid_reference"],
        )

    if not slots:
        draft.status = AppointmentDraftStatus.AWAITING_SLOT
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(
            "Não encontrei horários disponíveis para esse serviço nessa data. "
            "Pode me dizer outra data ou período?"
        )

    selected = _select_slot(data, slots)
    if selected is not None:
        data["selected_slot"] = _slot_data(selected)
        draft.status = AppointmentDraftStatus.AWAITING_CONFIRMATION
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(_confirmation_text(data))

    offered = [_slot_data(slot) for slot in _presentable_slots(slots, data)]
    data["offered_slots"] = offered
    draft.status = AppointmentDraftStatus.AWAITING_SLOT
    draft.collected_data = data
    draft.last_message_id = inbound_message.id
    db.commit()
    return SchedulingConversationResult(_slot_options_text(data, offered))


def _confirm_appointment(
    db: Session,
    company: Company,
    customer: Customer,
    conversation: Conversation,
    inbound_message: Message,
    agent: Agent,
    draft: AppointmentDraft,
    data: dict,
) -> SchedulingConversationResult:
    selected = data.get("selected_slot") or {}
    try:
        appointment = create_confirmed_appointment(
            db,
            company,
            AppointmentCreateCommand(
                service_id=uuid.UUID(data["service_id"]),
                professional_id=uuid.UUID(selected["professional_id"]),
                starts_at=datetime.fromisoformat(selected["starts_at"]),
                timezone=selected["timezone"],
                customer_name=customer.display_name or "Cliente",
                customer_contact=customer.external_customer_id,
                customer_id=customer.id,
                conversation_id=conversation.id,
                created_by_agent_id=agent.id,
                confirmation_message_id=inbound_message.id,
                source="agent",
                notes="Agendamento criado pela conversa GuildBox.",
                idempotency_key=uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"guildbox:appointment:{draft.id}:{inbound_message.id}",
                ),
            ),
        )
    except AppointmentConflictError:
        data.pop("selected_slot", None)
        data.pop("offered_slots", None)
        draft.status = AppointmentDraftStatus.AWAITING_SLOT
        draft.collected_data = data
        draft.last_message_id = inbound_message.id
        db.commit()
        return SchedulingConversationResult(
            "Esse horário acabou de ficar indisponível. Vou consultar novas opções "
            "para você."
        )

    draft.status = AppointmentDraftStatus.COMPLETED
    draft.completed_appointment_id = appointment.id
    draft.collected_data = data
    draft.last_message_id = inbound_message.id
    db.commit()
    return SchedulingConversationResult(
        "Agendamento confirmado: "
        f"{data.get('service_name', 'serviço')} com {appointment.professional_name_snapshot} "
        f"em {_format_datetime(appointment.starts_at)}."
    )


def _candidate_slots(db: Session, company: Company, data: dict) -> list[AvailableSlot]:
    service_id = uuid.UUID(data["service_id"])
    target = date.fromisoformat(data["target_date"])
    slots = list_available_slots(db, company, service_id, target, limit=100)
    return _filter_slots(slots, data)


def _presentable_slots(slots: list[AvailableSlot], data: dict) -> list[AvailableSlot]:
    if data.get("preferred_period"):
        return slots[:4]

    by_period: dict[str, list[AvailableSlot]] = {period: [] for period in PERIODS}
    for slot in slots:
        period = _slot_period(slot.starts_at, slot.timezone)
        if period is not None:
            by_period[period].append(slot)

    selected: list[AvailableSlot] = []
    per_period_limit = 2 if not data.get("preferred_professional_name") else 3
    for period in ("manha", "tarde", "noite"):
        selected.extend(by_period[period][:per_period_limit])

    return selected[:6] or slots[:4]


def _select_slot(data: dict, slots: list[AvailableSlot]) -> AvailableSlot | None:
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
            and _normalize(slot.professional_name) != preferred_professional
        ):
            continue
        matches.append(slot)
    return matches[0] if len(matches) == 1 else None


def _filter_slots(slots: list[AvailableSlot], data: dict) -> list[AvailableSlot]:
    preferred_professional = data.get("preferred_professional_name")
    preferred_period = data.get("preferred_period")
    filtered = slots
    if preferred_professional:
        filtered = [
            slot
            for slot in filtered
            if _normalize(slot.professional_name) == preferred_professional
        ]
    if preferred_period:
        start_hour, end_hour = PERIODS[preferred_period]
        filtered = [
            slot
            for slot in filtered
            if start_hour <= slot.starts_at.astimezone(ZoneInfo(slot.timezone)).hour < end_hour
        ]
    return filtered


def _slot_data(slot: AvailableSlot) -> dict:
    return {
        "professional_id": str(slot.professional_id),
        "professional_name": slot.professional_name,
        "starts_at": slot.starts_at.isoformat(),
        "ends_at": slot.ends_at.isoformat(),
        "timezone": slot.timezone,
        "duration_minutes": slot.duration_minutes,
    }


def _looks_like_scheduling(normalized: str) -> bool:
    return any(term in normalized for term in INTENT_TERMS)


def _is_confirmation(normalized: str) -> bool:
    return any(term == normalized or term in normalized for term in CONFIRM_TERMS)


def _is_light_touch(normalized: str) -> bool:
    normalized = _normalize_words(normalized)
    if normalized in LIGHT_TOUCH_TERMS:
        return True
    return any(
        normalized == f"{prefix} {suffix}"
        for prefix in LIGHT_TOUCH_PREFIXES
        for suffix in LIGHT_TOUCH_SUFFIXES
    )


def _is_cancel(normalized: str) -> bool:
    cancel_patterns = (
        r"\bcancel(ar|a|ei|e)?\b",
        r"\bdesist(ir|o|i)?\b",
        r"\bnao quero mais\b",
        r"\bnão quero mais\b",
        r"\bnao vou agendar\b",
        r"\bnão vou agendar\b",
        r"\bnao quero agendar\b",
        r"\bnão quero agendar\b",
        r"\bdeixa (pra|para) la\b",
        r"\besquece\b",
        r"\bmudando de assunto\b",
        r"\bquero falar de outra coisa\b",
    )
    return any(re.search(pattern, normalized) for pattern in cancel_patterns)


def _active_draft_reminder_text(data: dict) -> str:
    service = data.get("service_name") or "um serviço"
    date_text = _format_date_for_message(data.get("target_date"))
    if data.get("selected_slot"):
        return (
            f"Olá! Ainda estou com seu agendamento de {service}{date_text} "
            "aguardando confirmação. Se quiser seguir, pode responder "
            "“sim, pode confirmar”. Se preferir parar, responda “não quero mais”."
        )
    if data.get("offered_slots"):
        return (
            f"Olá! Ainda estou com seu agendamento de {service}{date_text} em andamento. "
            "Você pode escolher uma das opções pelo número, horário ou profissional. "
            "Se preferir parar, responda “não quero mais”."
        )
    return (
        f"Olá! Ainda estou com seu agendamento de {service}{date_text} em andamento. "
        "Me diga a informação que falta ou responda “não quero mais” para cancelar."
    )


def _off_topic_draft_text(data: dict) -> str:
    service = data.get("service_name") or "um serviço"
    date_text = _format_date_for_message(data.get("target_date"))
    return (
        f"Tenho um agendamento de {service}{date_text} em aberto. "
        "Para eu seguir com outro assunto sem misturar as coisas, você quer cancelar "
        "essa tentativa de agendamento? Se sim, responda “sim, cancelar”. "
        "Se quiser continuar agendando, responda com a opção, horário ou profissional."
    )


def _format_date_for_message(value: str | None) -> str:
    if not value:
        return ""
    parsed = date.fromisoformat(value)
    return f" para {parsed.strftime('%d/%m/%Y')}"


def _missing_fields(data: dict) -> list[str]:
    missing = []
    if not data.get("service_id"):
        missing.append("service")
    if not data.get("target_date"):
        missing.append("date")
    return missing


def _question_for_missing(
    missing: list[str],
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> str:
    names = ", ".join((knowledge.name or "Servico") for knowledge, _, _ in services[:5])
    if missing == ["service"]:
        return f"Qual serviço você quer agendar? Tenho estas opções: {names}."
    if missing == ["date"]:
        return "Para qual data você quer marcar? Pode me dizer como amanhã, sexta ou 28/07."
    return (
        "Consigo te ajudar com o agendamento. Qual serviço e data você prefere? "
        f"Opções de serviço: {names}."
    )


def _slot_options_text(data: dict, offered: list[dict]) -> str:
    lines = [
        f"Encontrei estes horários para {data.get('service_name', 'o serviço')}:"
    ]
    current_period = None
    for index, slot in enumerate(offered, start=1):
        starts_at = datetime.fromisoformat(slot["starts_at"])
        period = _slot_period(starts_at, slot["timezone"])
        if period != current_period:
            current_period = period
            if period is not None:
                lines.append(f"{PERIOD_LABELS[period]}:")
        lines.append(
            f"{index}. {_format_datetime(starts_at)} com {slot['professional_name']}"
        )
    lines.append(
        "Qual opção você prefere? Pode responder com o número, horário ou profissional."
    )
    return "\n".join(lines)


def _confirmation_text(data: dict) -> str:
    slot = data["selected_slot"]
    starts_at = datetime.fromisoformat(slot["starts_at"])
    return (
        "Posso confirmar o agendamento de "
        f"{data.get('service_name', 'serviço')} com {slot['professional_name']} "
        f"em {_format_datetime(starts_at)}?"
    )


def _format_datetime(value: datetime) -> str:
    local = value.astimezone(value.tzinfo or ZoneInfo("America/Fortaleza"))
    return local.strftime("%d/%m/%Y às %H:%M")


def _slot_period(starts_at: datetime, timezone: str) -> str | None:
    hour = starts_at.astimezone(ZoneInfo(timezone)).hour
    for period, (start_hour, end_hour) in PERIODS.items():
        if start_hour <= hour < end_hour:
            return period
    return None


def _match_service(
    normalized: str,
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> tuple[Knowledge, CatalogItem, ServiceDetails] | None:
    matches = [
        row
        for row in services
        if row[0].name and _normalize(row[0].name) in normalized
    ]
    if len(matches) == 1:
        return matches[0]
    token_matches = []
    words = set(normalized.split())
    for row in services:
        name = row[0].name or ""
        service_words = {word for word in _normalize(name).split() if len(word) >= 4}
        if service_words and service_words & words:
            token_matches.append(row)
    return token_matches[0] if len(token_matches) == 1 else None


def _extract_date(normalized: str, today: date) -> date | None:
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
    for label, weekday in WEEKDAYS.items():
        if re.search(rf"\b{label}\b", normalized) and not re.search(
            rf"\b{label}\s+opcao\b",
            normalized,
        ):
            days = (weekday - today.weekday()) % 7
            return today + timedelta(days=days or 7)
    return None


def _extract_time(normalized: str) -> str | None:
    match = re.search(
        r"\b([01]?\d|2[0-3])\s*(?::|h|hora|horas)\s*([0-5]\d)?\b",
        normalized,
    )
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    return f"{hour:02d}:{minute:02d}"


def _extract_period(normalized: str) -> str | None:
    for label in PERIODS:
        if re.search(rf"\b{label}\b", normalized):
            return label
    return None


def _extract_option_index(normalized: str) -> int | None:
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


def _select_offered_slot(
    normalized: str,
    offered: list[dict],
    preferred_time: str | None,
    preferred_period: str | None,
) -> dict | str | None:
    matches = [
        slot
        for slot in offered
        if _normalize(slot.get("professional_name", "")) in normalized
    ]
    if preferred_period is not None:
        period_matches = [
            slot
            for slot in (matches or offered)
            if _slot_period(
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


def _extract_professional_name(normalized: str, offered: list[dict]) -> str | None:
    for slot in offered:
        name = _normalize(slot.get("professional_name", ""))
        if name and name in normalized:
            return name
    return None


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())
    value = "".join(character for character in value if not unicodedata.combining(character))
    return re.sub(r"\s+", " ", value).strip()


def _normalize_words(value: str) -> str:
    value = "".join(character if character.isalnum() else " " for character in value)
    return " ".join(value.split())
