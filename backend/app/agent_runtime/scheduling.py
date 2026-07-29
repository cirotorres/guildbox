"""Capability de agenda conversacional.

Hoje ela usa o motor interno do GuildBox. A fronteira deste arquivo é o gancho
para um adapter futuro do GiroBox ou de outro provedor de calendário, mantendo o
runtime e o pipeline de conversas estáveis.
"""

from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnContext,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.intents import AgentIntent
from app.scheduling import core as scheduling_core
from app.scheduling import policy as scheduling_policy


class AppointmentCapability:
    kind = AgentCapabilityKind.APPOINTMENT

    def handle(self, context: AgentTurnContext) -> AgentTurnResult | None:
        has_active_draft = scheduling_core.has_active_draft(
            context.db,
            context.company,
            context.conversation,
        )
        if (
            context.intent == AgentIntent.BUSINESS_INFO_QUESTION
            and not has_active_draft
        ):
            return None
        if scheduling_policy.is_scheduling_info_only(context.inbound_message.content):
            return None

        looks_like_scheduling = scheduling_core.looks_like_scheduling_request(
            context.inbound_message.content
        )
        if not context.agent.appointments_enabled:
            if (
                context.intent != AgentIntent.APPOINTMENT_CREATE_REQUEST
                and not looks_like_scheduling
            ):
                return None
            return AgentTurnResult(
                kind=AgentTurnKind.WAITING_HUMAN,
                answer=scheduling_policy.APPOINTMENT_DISABLED_MESSAGE,
                needs_human=True,
                capability=self.kind,
                warnings=["appointment_disabled"],
            )

        result = scheduling_core.handle_conversation_message(
            context.db,
            context.company,
            customer=context.customer,
            conversation_obj=context.conversation,
            inbound_message=context.inbound_message,
            agent=context.agent,
            intent=context.intent,
        )
        if result is None:
            if (
                context.intent == AgentIntent.APPOINTMENT_CREATE_REQUEST
                or looks_like_scheduling
            ):
                return AgentTurnResult(
                    kind=AgentTurnKind.APPOINTMENT_RESPONSE,
                    answer=scheduling_policy.APPOINTMENT_CAPABILITY_GUARDRAIL_MESSAGE,
                    needs_human=False,
                    capability=self.kind,
                    warnings=["appointment_guardrail"],
                )
            return None

        return AgentTurnResult(
            kind=(
                AgentTurnKind.WAITING_HUMAN
                if result.needs_human
                else AgentTurnKind.APPOINTMENT_RESPONSE
            ),
            answer=result.answer,
            needs_human=result.needs_human,
            capability=self.kind,
            warnings=result.warnings or [],
        )
