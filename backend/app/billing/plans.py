"""Definição centralizada dos planos e seus limites.

Regra BR-015: os limites dos planos NUNCA devem estar espalhados pelo código.
Este é o único lugar que descreve o que cada plano permite. Qualquer
verificação de limite (criar canal, criar agente) consulta estas estruturas.
"""

from dataclasses import dataclass
from enum import StrEnum


class Plan(StrEnum):
    BASIC = "basic"
    PRO = "pro"


@dataclass(frozen=True)
class PlanLimits:
    """Limites de um plano. Ver BR-013 (Basic) e BR-014 (Pro)."""

    max_instagram_channels: int
    max_whatsapp_channels: int
    max_agents_per_channel: int


PLAN_LIMITS: dict[Plan, PlanLimits] = {
    Plan.BASIC: PlanLimits(
        max_instagram_channels=1,
        max_whatsapp_channels=1,
        max_agents_per_channel=1,
    ),
    Plan.PRO: PlanLimits(
        max_instagram_channels=3,
        max_whatsapp_channels=3,
        max_agents_per_channel=3,
    ),
}


def limits_for(plan: Plan) -> PlanLimits:
    return PLAN_LIMITS[plan]
