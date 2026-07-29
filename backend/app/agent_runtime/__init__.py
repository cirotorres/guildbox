"""Runtime interno do Funcionário Virtual."""

from typing import TYPE_CHECKING

from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnContext,
    AgentTurnKind,
    AgentTurnResult,
)

if TYPE_CHECKING:
    from app.agent_runtime.runtime import run_agent_turn as run_agent_turn

__all__ = [
    "AgentCapabilityKind",
    "AgentTurnContext",
    "AgentTurnKind",
    "AgentTurnResult",
    "run_agent_turn",
]


def __getattr__(name: str):
    if name == "run_agent_turn":
        from app.agent_runtime.runtime import run_agent_turn

        return run_agent_turn
    raise AttributeError(name)
