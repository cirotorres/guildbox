"""Guardrails determinísticos que rodam antes do planner (spec 0008)."""

import re

from app.agent_runtime.intents import HUMAN_PATTERNS, normalize_message


def is_explicit_human_request(message: str) -> bool:
    """Pedido explícito de pessoa/atendente: handoff sem chamar o planner."""
    normalized = normalize_message(message)
    return any(re.search(pattern, normalized) for pattern in HUMAN_PATTERNS)
