"""Contratos da V2 do agente especialista em agendamento."""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any


class SchedulingAgentSessionState(StrEnum):
    """Estado conversacional do especialista de agenda."""

    COLLECTING = "collecting"
    OFFERING_SLOTS = "offering_slots"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ABANDONED = "abandoned"
    NEEDS_HUMAN = "needs_human"


class SchedulingAgentAction(StrEnum):
    """Ação lógica solicitada pelo especialista ao host."""

    ASK_USER = "ask_user"
    OFFER_SLOTS = "offer_slots"
    SELECT_SLOT = "select_slot"
    CREATE_APPOINTMENT = "create_appointment"
    LIST_APPOINTMENTS = "list_appointments"
    SELECT_APPOINTMENT = "select_appointment"
    CANCEL_APPOINTMENT = "cancel_appointment"
    CANCEL_SESSION = "cancel_session"
    RETURN_TO_PRIMARY_AGENT = "return_to_primary_agent"
    REQUEST_HUMAN = "request_human"


@dataclass(frozen=True)
class SchedulingAgentTurn:
    """Resposta conversacional do especialista para um turno."""

    answer: str
    state: SchedulingAgentSessionState
    action: SchedulingAgentAction
    needs_human: bool = False
    should_return_control: bool = False
    warnings: list[str] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SchedulingAgentMemory:
    """Memória mínima de uma tentativa de agendamento."""

    service_id: str | None = None
    service_name: str | None = None
    target_date: date | None = None
    preferred_period: str | None = None
    preferred_time: str | None = None
    professional_name: str | None = None
    customer_name: str | None = None
    notes: str | None = None
    offered_slots: list[dict[str, Any]] = field(default_factory=list)
    selected_slot: dict[str, Any] | None = None
    offered_appointments: list[dict[str, Any]] = field(default_factory=list)
    selected_appointment: dict[str, Any] | None = None
    appointment_id: str | None = None
    updated_at: datetime | None = None
