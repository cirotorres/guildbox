"""Seleção e serialização de slots (`scheduling/slots.py`), usada pela agenda V2."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.scheduling import slots
from app.scheduling.schemas import AvailableSlot

pytestmark = pytest.mark.no_db


def _slot(*, professional_name: str, starts_at: datetime) -> AvailableSlot:
    return AvailableSlot(
        professional_id=uuid.uuid4(),
        professional_name=professional_name,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=45),
        timezone="America/Fortaleza",
        duration_minutes=45,
    )


def test_slots_filter_present_and_serialize_available_slots() -> None:
    ana_morning = _slot(
        professional_name="Ana", starts_at=datetime(2026, 7, 30, 8, 0, tzinfo=UTC)
    )
    rafael_afternoon = _slot(
        professional_name="Rafael", starts_at=datetime(2026, 7, 30, 16, 0, tzinfo=UTC)
    )
    slots_list = [ana_morning, rafael_afternoon]

    filtered = slots.filter_slots(
        slots_list, {"preferred_professional_name": slots.normalize_text("Rafáel ")}
    )
    offered = slots.presentable_slots(slots_list, {})
    serialized = slots.slot_to_data(rafael_afternoon)

    assert filtered == [rafael_afternoon]
    assert {slot.professional_name for slot in offered} == {"Ana", "Rafael"}
    assert serialized["professional_name"] == "Rafael"
    assert serialized["starts_at"] == rafael_afternoon.starts_at.isoformat()
    assert set(slots.PERIODS) == {"manha", "tarde", "noite"}
