"""Scheduling Agent V2 — especialista conversacional de agenda.

Este pacote nasce isolado da V1. A V1 continua em `app.scheduling.conversation`;
a V2 terá sessão, prompt e contrato próprios para futuramente ser usada tanto
pelo GuildBox quanto por adapters externos como GiroBox.
"""

from app.scheduling.agent_v2.adapters import (
    AppointmentReservationRequest,
    GuildBoxSchedulingAdapter,
    ReservableItem,
    ReservableSlot,
    SchedulingHostAdapter,
)
from app.scheduling.agent_v2.core import (
    SchedulingAgentDecision,
    SchedulingAgentInput,
    start_or_continue,
)
from app.scheduling.agent_v2.types import (
    SchedulingAgentAction,
    SchedulingAgentSessionState,
    SchedulingAgentTurn,
)

__all__ = [
    "SchedulingAgentAction",
    "SchedulingAgentDecision",
    "SchedulingAgentInput",
    "SchedulingAgentSessionState",
    "SchedulingAgentTurn",
    "AppointmentReservationRequest",
    "GuildBoxSchedulingAdapter",
    "ReservableItem",
    "ReservableSlot",
    "SchedulingHostAdapter",
    "start_or_continue",
]
