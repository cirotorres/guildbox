"""Tipos internos compartilhados pelo Scheduling Core."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class SchedulingConversationResult:
    answer: str
    needs_human: bool = False
    warnings: list[str] | None = None


@dataclass(frozen=True)
class AppointmentExtraction:
    """Dados operacionais extraídos da mensagem antes de validar no calendário."""

    normalized: str
    looks_like_operation: bool
    target_date: date | None
    preferred_time: str | None
    preferred_period: str | None
    selected_index: int | None
    is_cancel: bool
    is_confirmation: bool
    is_light_touch: bool
    suggestion_source: str | None = None
