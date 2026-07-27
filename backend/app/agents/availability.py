"""Avaliação determinística da agenda semanal do Agent."""

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from app.agents.models import Agent


def is_available(agent: Agent, at: datetime | None = None) -> bool:
    """Agenda vazia significa 24/7; intervalos usam o fuso IANA do Agent."""
    if not agent.weekly_schedule:
        return True

    instant = at or datetime.now(UTC)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    local = instant.astimezone(ZoneInfo(agent.timezone))
    weekday = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )[local.weekday()]
    current_time = local.time().replace(tzinfo=None)
    windows = agent.weekly_schedule.get(weekday, [])
    return any(
        _parse_time(window["start"]) <= current_time < _parse_time(window["end"])
        for window in windows
    )


def _parse_time(value: str | time) -> time:
    return value if isinstance(value, time) else time.fromisoformat(value)
