"""Capability de agenda conversacional.

Hoje ela usa o motor interno do GuildBox. A fronteira deste arquivo é o gancho
para um adapter futuro do GiroBox ou de outro provedor de calendário, mantendo o
runtime e o pipeline de conversas estáveis.
"""

import re
import unicodedata
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.agent_runtime.capabilities import (
    AgentCapabilityKind,
    AgentTurnContext,
    AgentTurnKind,
    AgentTurnResult,
)
from app.agent_runtime.intents import AgentIntent
from app.core.config import get_settings
from app.knowledge import catalog_lookup
from app.knowledge.models import AvailabilityStatus, Knowledge
from app.knowledge.pricing import format_price
from app.scheduling import core as scheduling_core
from app.scheduling import policy as scheduling_policy
from app.scheduling import repository as scheduling_repository
from app.scheduling import slots as scheduling_slots
from app.scheduling.agent_v2 import sessions as scheduling_agent_sessions
from app.scheduling.agent_v2.adapters import GuildBoxSchedulingAdapter
from app.scheduling.agent_v2.core import (
    SchedulingAgentDecision,
    SchedulingAgentInput,
)
from app.scheduling.agent_v2.core import (
    start_or_continue as start_or_continue_scheduling_v2,
)
from app.scheduling.agent_v2.types import (
    SchedulingAgentAction,
    SchedulingAgentMemory,
    SchedulingAgentSessionState,
    SchedulingAgentTurn,
)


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


class AppointmentCapabilityV2:
    """Capability de agenda usando o especialista conversacional V2."""

    kind = AgentCapabilityKind.APPOINTMENT

    def handle(self, context: AgentTurnContext) -> AgentTurnResult | None:
        if context.planner is not None:
            return self._handle_planned(context)
        active_session = scheduling_agent_sessions.get_active(
            context.db,
            context.company,
            context.conversation,
        )
        if (
            context.intent == AgentIntent.BUSINESS_INFO_QUESTION
            and active_session is None
        ):
            return None
        if (
            scheduling_policy.is_scheduling_info_only(context.inbound_message.content)
            and active_session is None
        ):
            return None

        looks_like_scheduling = scheduling_core.looks_like_scheduling_request(
            context.inbound_message.content
        )
        wants_real_appointment_cancel = _is_real_appointment_cancel_request(
            context.inbound_message.content
        )
        wants_appointment_status = _is_appointment_status_request(
            context.inbound_message.content,
            context.intent,
        )
        if not context.agent.appointments_enabled:
            if (
                active_session is None
                and context.intent != AgentIntent.APPOINTMENT_CREATE_REQUEST
                and not looks_like_scheduling
                and not wants_real_appointment_cancel
                and not wants_appointment_status
            ):
                return None
            return AgentTurnResult(
                kind=AgentTurnKind.WAITING_HUMAN,
                answer=scheduling_policy.APPOINTMENT_DISABLED_MESSAGE,
                needs_human=True,
                capability=self.kind,
                warnings=["appointment_disabled"],
            )

        if (
            active_session is None
            and context.intent != AgentIntent.APPOINTMENT_CREATE_REQUEST
            and not looks_like_scheduling
            and not wants_real_appointment_cancel
            and not wants_appointment_status
        ):
            return None

        return self._run_session(context, active_session)

    def _handle_planned(self, context: AgentTurnContext) -> AgentTurnResult | None:
        """Rota `scheduling` decidida pelo planner (spec 0008): sem detectores de entrada."""
        signal = context.planner.scheduling_signal
        operation = signal.operation if signal is not None else "create"
        if operation == "info":
            return None
        if not context.agent.appointments_enabled:
            return AgentTurnResult(
                kind=AgentTurnKind.WAITING_HUMAN,
                answer=scheduling_policy.APPOINTMENT_DISABLED_MESSAGE,
                needs_human=True,
                capability=self.kind,
                warnings=["appointment_disabled"],
            )
        active_session = scheduling_agent_sessions.get_active(
            context.db,
            context.company,
            context.conversation,
        )
        return self._run_session(context, active_session)

    def _run_session(self, context: AgentTurnContext, active_session) -> AgentTurnResult:
        if active_session is None:
            active_session = scheduling_agent_sessions.open_for_conversation(
                context.db,
                context.company,
                customer=context.customer,
                conversation=context.conversation,
                owner_agent=context.agent,
                inbound_message=context.inbound_message,
            )

        memory = scheduling_agent_sessions.memory_from_payload(
            getattr(active_session, "memory", {})
        )
        available_services = _available_services(context)
        local_timezone = _agent_timezone(context)
        local_today = datetime.now(ZoneInfo(local_timezone)).date()
        if context.planner is not None and context.planner.scheduling_signal is not None:
            memory = _apply_planner_signal(
                memory,
                context.planner.scheduling_signal,
                available_services,
                current_date=local_today,
            )
        memory = _augment_memory_from_message(
            memory,
            context.inbound_message.content,
            available_services,
            current_date=local_today,
        )
        cancellation = _try_handle_appointment_cancellation(
            context,
            active_session,
            memory,
            current_date=local_today,
        )
        if cancellation is not None:
            return cancellation

        status_answer = _try_answer_existing_appointments_status(
            context,
            active_session,
            current_date=local_today,
        )
        if status_answer is not None:
            return status_answer

        slot_selection = _try_select_offered_slot(context, active_session, memory)
        if slot_selection is not None:
            return slot_selection

        slot_confirmation = _try_confirm_selected_slot(context, active_session, memory)
        if slot_confirmation is not None:
            return slot_confirmation

        catalog_answer = _try_answer_catalog_question(
            context,
            active_session,
            memory,
            available_services,
        )
        if catalog_answer is not None:
            return catalog_answer

        available_days_answer = _try_answer_available_days_question(
            context,
            active_session,
            memory,
        )
        if available_days_answer is not None:
            return available_days_answer

        decision = start_or_continue_scheduling_v2(
            SchedulingAgentInput(
                user_message=context.inbound_message.content,
                business_name=context.company.name,
                session_state=SchedulingAgentSessionState(active_session.status),
                memory=memory,
                available_services=available_services,
                channel=context.conversation.channel_name_snapshot,
                timezone=local_timezone,
                current_date=local_today,
            )
        )
        decision = _force_offer_slots_when_ready(decision, memory)
        decision = _execute_scheduling_v2_action(
            context,
            decision,
            memory,
            current_state=SchedulingAgentSessionState(active_session.status),
        )
        memory = _memory_after_decision(memory, decision)
        return _result_from_scheduling_v2_decision(
            context,
            active_session,
            decision,
            memory,
        )


def _result_from_scheduling_v2_decision(
    context: AgentTurnContext,
    active_session,
    decision: SchedulingAgentDecision,
    memory: SchedulingAgentMemory,
) -> AgentTurnResult:
    completed_appointment_id = _uuid_from_payload(
        decision.turn.payload.get("appointment_id")
    )
    if decision.turn.should_return_control:
        scheduling_agent_sessions.close(
            context.db,
            active_session,
            state=decision.turn.state,
            completed_appointment_id=completed_appointment_id,
        )
    else:
        scheduling_agent_sessions.update_after_turn(
            context.db,
            active_session,
            state=decision.turn.state,
            memory=memory,
            last_message_id=context.inbound_message.id,
            completed_appointment_id=completed_appointment_id,
        )

    return AgentTurnResult(
        kind=(
            AgentTurnKind.WAITING_HUMAN
            if decision.turn.needs_human
            else AgentTurnKind.APPOINTMENT_RESPONSE
        ),
        answer=decision.turn.answer,
        needs_human=decision.turn.needs_human,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=decision.turn.warnings,
    )


def _try_select_offered_slot(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
) -> AgentTurnResult | None:
    if SchedulingAgentSessionState(active_session.status) != (
        SchedulingAgentSessionState.OFFERING_SLOTS
    ):
        return None

    selected_slot = _select_offered_slot(
        context.inbound_message.content,
        memory.offered_slots,
    )
    if selected_slot is None:
        return None

    service_name = _selected_slot_service_name(selected_slot, memory)
    updated_memory = SchedulingAgentMemory(
        service_id=str(selected_slot.get("service_id") or memory.service_id or ""),
        service_name=service_name or memory.service_name,
        target_date=memory.target_date,
        preferred_period=memory.preferred_period,
        preferred_time=memory.preferred_time,
        professional_name=selected_slot.get("professional_name") or memory.professional_name,
        customer_name=memory.customer_name,
        notes=memory.notes,
        offered_slots=memory.offered_slots,
        selected_slot=selected_slot,
        offered_appointments=memory.offered_appointments,
        selected_appointment=memory.selected_appointment,
        appointment_id=memory.appointment_id,
        updated_at=memory.updated_at,
    )
    scheduling_agent_sessions.update_after_turn(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
        memory=updated_memory,
        last_message_id=context.inbound_message.id,
    )
    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer=(
            "Posso confirmar este horário para você?\n"
            f"{_format_selected_slot(selected_slot, service_name=service_name)}\n"
            "Se estiver tudo certo, responda “sim, pode confirmar”."
        ),
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_slot_selected"],
    )


def _try_confirm_selected_slot(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
) -> AgentTurnResult | None:
    if SchedulingAgentSessionState(active_session.status) != (
        SchedulingAgentSessionState.AWAITING_CONFIRMATION
    ):
        return None
    if not memory.selected_slot or not _is_confirmation_message(
        context.inbound_message.content
    ):
        return None

    decision = SchedulingAgentDecision(
        turn=SchedulingAgentTurn(
            answer="Vou confirmar o agendamento.",
            state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
            action=SchedulingAgentAction.CREATE_APPOINTMENT,
            payload={"selected_slot": memory.selected_slot},
        ),
        system_prompt="deterministic-confirmation",
        host_contract="guildbox-scheduling-adapter",
    )
    decision = _execute_scheduling_v2_action(
        context,
        decision,
        memory,
        current_state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
    )
    memory = _memory_after_decision(memory, decision)
    return _result_from_scheduling_v2_decision(
        context,
        active_session,
        decision,
        memory,
    )


def _try_answer_catalog_question(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
    services: list[dict],
) -> AgentTurnResult | None:
    if context.planner is not None or not _is_catalog_question(context.inbound_message.content):
        return None
    matched_service = _match_service(context.inbound_message.content, services)
    if matched_service is None and memory.service_id:
        matched_service = next(
            (item for item in services if str(item.get("id")) == memory.service_id),
            None,
        )
    if matched_service is None:
        return None

    updated_memory = SchedulingAgentMemory(
        service_id=str(matched_service.get("id") or memory.service_id),
        service_name=str(matched_service.get("name") or memory.service_name),
        target_date=memory.target_date,
        preferred_period=memory.preferred_period,
        preferred_time=memory.preferred_time,
        professional_name=memory.professional_name,
        customer_name=memory.customer_name,
        notes=memory.notes,
        offered_slots=memory.offered_slots,
        selected_slot=memory.selected_slot,
        offered_appointments=memory.offered_appointments,
        selected_appointment=memory.selected_appointment,
        appointment_id=memory.appointment_id,
        updated_at=memory.updated_at,
    )
    scheduling_agent_sessions.update_after_turn(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.COLLECTING,
        memory=updated_memory,
        last_message_id=context.inbound_message.id,
    )
    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer=_catalog_service_answer(matched_service, updated_memory),
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_catalog_answer"],
    )


def _try_answer_available_days_question(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
) -> AgentTurnResult | None:
    if context.planner is not None or not _is_available_days_question(
        context.inbound_message.content
    ):
        return None
    service_id = _uuid_from_payload(memory.service_id)
    if service_id is None:
        return None

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    local_timezone = _agent_timezone(context)
    local_today = datetime.now(ZoneInfo(local_timezone)).date()
    available_dates: list[date] = []
    for offset in range(1, 15):
        candidate_date = local_today + timedelta(days=offset)
        try:
            slots = adapter.list_slots(service_id, candidate_date, limit=20)
        except Exception:
            return None
        if _filter_slots_by_period(slots, memory.preferred_period):
            available_dates.append(candidate_date)
        if len(available_dates) >= 5:
            break

    if not available_dates:
        answer = (
            "Não encontrei dias disponíveis nos próximos 14 dias para esse serviço. "
            "Você quer tentar outro serviço ou chamar atendimento humano?"
        )
    else:
        formatted_dates = ", ".join(item.strftime("%d/%m/%Y") for item in available_dates)
        answer = (
            f"Encontrei disponibilidade em: {formatted_dates}. "
            "Qual desses dias você prefere?"
        )

    scheduling_agent_sessions.update_after_turn(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.COLLECTING,
        memory=memory,
        last_message_id=context.inbound_message.id,
    )
    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer=answer,
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_available_days_answer"],
    )


def _try_answer_existing_appointments_status(
    context: AgentTurnContext,
    active_session,
    *,
    current_date: date,
) -> AgentTurnResult | None:
    message = context.inbound_message.content
    if not _is_appointment_status_request(message, context.intent):
        return None
    if _is_real_appointment_cancel_request(message):
        return None

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        appointments = _appointment_payloads(
            adapter.list_customer_confirmed_appointments(
                starts_from=datetime.now(UTC),
                limit=10,
            )
        )
    except Exception:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não consegui consultar seus agendamentos com segurança agora. "
                "Vou chamar atendimento humano para conferir isso com você."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_status_lookup_failed"],
        )

    target_date = _extract_target_date(message, current_date=current_date)
    if target_date is not None:
        appointments = [
            item
            for item in appointments
            if _appointment_date(item) == target_date
        ]

    scheduling_agent_sessions.close(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.COMPLETED,
    )

    if not appointments:
        return AgentTurnResult(
            kind=AgentTurnKind.APPOINTMENT_RESPONSE,
            answer=(
                "Não encontrei agendamentos confirmados futuros vinculados a este "
                "atendimento. Se você acredita que existe um agendamento, posso chamar "
                "um atendente humano para conferir."
            ),
            needs_human=False,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_status_no_appointments"],
        )

    if len(appointments) == 1:
        return AgentTurnResult(
            kind=AgentTurnKind.APPOINTMENT_RESPONSE,
            answer=(
                "Encontrei este agendamento confirmado:\n"
                f"{_format_selected_appointment(appointments[0])}"
            ),
            needs_human=False,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_status_answered"],
        )

    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer="\n".join(
            [
                "Encontrei estes agendamentos confirmados:",
                *_format_appointment_option_lines(appointments),
            ]
        ),
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_status_answered"],
    )


def _try_handle_appointment_cancellation(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
    *,
    current_date: date,
) -> AgentTurnResult | None:
    current_state = SchedulingAgentSessionState(active_session.status)
    message = context.inbound_message.content

    if memory.selected_appointment and current_state == (
        SchedulingAgentSessionState.AWAITING_CONFIRMATION
    ):
        if _is_confirmation_message(message) or _is_cancel_confirmation_message(message):
            return _cancel_selected_appointment(context, active_session, memory)
        if _is_negative_confirmation_message(message):
            scheduling_agent_sessions.close(
                context.db,
                active_session,
                state=SchedulingAgentSessionState.CANCELLED,
            )
            return AgentTurnResult(
                kind=AgentTurnKind.APPOINTMENT_RESPONSE,
                answer=(
                    "Tudo bem, mantive o agendamento como está. "
                    "Se precisar de outra coisa, continuo por aqui."
                ),
                needs_human=False,
                capability=AgentCapabilityKind.APPOINTMENT,
                warnings=["scheduling_v2_cancel_appointment_refused"],
            )
        return None

    if memory.offered_appointments:
        selected_appointment = _select_offered_appointment(
            message,
            memory.offered_appointments,
        )
        if selected_appointment is not None:
            updated_memory = _memory_with_selected_appointment(
                memory,
                selected_appointment,
            )
            scheduling_agent_sessions.update_after_turn(
                context.db,
                active_session,
                state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
                memory=updated_memory,
                last_message_id=context.inbound_message.id,
            )
            return AgentTurnResult(
                kind=AgentTurnKind.APPOINTMENT_RESPONSE,
                answer=(
                    "Encontrei este agendamento:\n"
                    f"{_format_selected_appointment(selected_appointment)}\n"
                    "Você confirma que deseja cancelar? Responda “sim, cancelar” "
                    "para eu cancelar com segurança."
                ),
                needs_human=False,
                capability=AgentCapabilityKind.APPOINTMENT,
                warnings=["scheduling_v2_cancel_appointment_selected"],
            )

    if not _is_real_appointment_cancel_request(message):
        return None

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        appointments = _appointment_payloads(
            adapter.list_customer_confirmed_appointments(
                starts_from=datetime.now(UTC),
                limit=10,
            )
        )
    except Exception:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não consegui consultar seus agendamentos com segurança agora. "
                "Vou chamar atendimento humano para conferir isso com você."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_lookup_failed"],
        )

    target_date = _extract_target_date(message, current_date=current_date)
    if target_date is not None:
        appointments = [
            item
            for item in appointments
            if _appointment_date(item) == target_date
        ]

    if not appointments:
        scheduling_agent_sessions.close(
            context.db,
            active_session,
            state=SchedulingAgentSessionState.NEEDS_HUMAN,
        )
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não encontrei um agendamento confirmado futuro vinculado a este "
                "atendimento. Vou chamar atendimento humano para conferir com segurança."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_appointment_not_found"],
        )

    if len(appointments) == 1:
        selected_appointment = appointments[0]
        updated_memory = _memory_with_selected_appointment(
            memory,
            selected_appointment,
        )
        scheduling_agent_sessions.update_after_turn(
            context.db,
            active_session,
            state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
            memory=updated_memory,
            last_message_id=context.inbound_message.id,
        )
        return AgentTurnResult(
            kind=AgentTurnKind.APPOINTMENT_RESPONSE,
            answer=(
                "Encontrei este agendamento confirmado:\n"
                f"{_format_selected_appointment(selected_appointment)}\n"
                "Você confirma que deseja cancelar? Responda “sim, cancelar” "
                "para eu cancelar com segurança."
            ),
            needs_human=False,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_appointment_confirmation_requested"],
        )

    updated_memory = SchedulingAgentMemory(
        service_id=memory.service_id,
        service_name=memory.service_name,
        target_date=memory.target_date,
        preferred_period=memory.preferred_period,
        preferred_time=memory.preferred_time,
        professional_name=memory.professional_name,
        customer_name=memory.customer_name,
        notes=memory.notes,
        offered_slots=memory.offered_slots,
        selected_slot=memory.selected_slot,
        offered_appointments=appointments,
        selected_appointment=None,
        appointment_id=memory.appointment_id,
        updated_at=memory.updated_at,
    )
    scheduling_agent_sessions.update_after_turn(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.OFFERING_SLOTS,
        memory=updated_memory,
        last_message_id=context.inbound_message.id,
    )
    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer="\n".join(
            [
                "Encontrei estes agendamentos confirmados. Qual você deseja cancelar?",
                *_format_appointment_option_lines(appointments),
                "Responda com o número da opção, horário ou profissional.",
            ]
        ),
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_cancel_appointments_offered"],
    )


def _cancel_selected_appointment(
    context: AgentTurnContext,
    active_session,
    memory: SchedulingAgentMemory,
) -> AgentTurnResult:
    selected_appointment = memory.selected_appointment
    if selected_appointment is None:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não consegui identificar qual agendamento cancelar. "
                "Vou chamar atendimento humano para conferir com segurança."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_missing_selected_appointment"],
        )

    appointment_id = _uuid_from_payload(selected_appointment.get("id"))
    if appointment_id is None:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não consegui validar esse agendamento com segurança. "
                "Vou chamar atendimento humano para conferir antes de cancelar."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_invalid_selected_appointment"],
        )

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        adapter.cancel_reservation(
            appointment_id,
            reason="Cancelado pelo cliente via conversa GuildBox.",
        )
    except Exception:
        return AgentTurnResult(
            kind=AgentTurnKind.WAITING_HUMAN,
            answer=(
                "Não consegui cancelar esse agendamento com segurança agora. "
                "Vou chamar atendimento humano para conferir sua solicitação."
            ),
            needs_human=True,
            capability=AgentCapabilityKind.APPOINTMENT,
            warnings=["scheduling_v2_cancel_failed"],
        )

    scheduling_agent_sessions.close(
        context.db,
        active_session,
        state=SchedulingAgentSessionState.COMPLETED,
        completed_appointment_id=appointment_id,
    )
    return AgentTurnResult(
        kind=AgentTurnKind.APPOINTMENT_RESPONSE,
        answer=(
            "Pronto, cancelei este agendamento:\n"
            f"{_format_selected_appointment(selected_appointment)}"
        ),
        needs_human=False,
        capability=AgentCapabilityKind.APPOINTMENT,
        warnings=["scheduling_v2_appointment_cancelled"],
    )


def _force_offer_slots_when_ready(
    decision: SchedulingAgentDecision,
    memory: SchedulingAgentMemory,
) -> SchedulingAgentDecision:
    if decision.turn.action in {
        SchedulingAgentAction.OFFER_SLOTS,
        SchedulingAgentAction.SELECT_SLOT,
        SchedulingAgentAction.CREATE_APPOINTMENT,
        SchedulingAgentAction.LIST_APPOINTMENTS,
        SchedulingAgentAction.SELECT_APPOINTMENT,
        SchedulingAgentAction.CANCEL_APPOINTMENT,
        SchedulingAgentAction.CANCEL_SESSION,
        SchedulingAgentAction.REQUEST_HUMAN,
        SchedulingAgentAction.RETURN_TO_PRIMARY_AGENT,
    }:
        return decision
    if not memory.service_id or memory.target_date is None:
        return decision

    return _replace_turn(
        decision,
        answer="Vou consultar os horários disponíveis para você.",
        state=SchedulingAgentSessionState.COLLECTING,
        action=SchedulingAgentAction.OFFER_SLOTS,
        warnings=[*decision.turn.warnings, "scheduling_v2_forced_offer_slots"],
        payload={
            **decision.turn.payload,
            "service_id": memory.service_id,
            "service_name": memory.service_name,
            "target_date": memory.target_date.isoformat(),
            "preferred_period": memory.preferred_period,
            "preferred_time": memory.preferred_time,
        },
    )


def _execute_scheduling_v2_action(
    context: AgentTurnContext,
    decision: SchedulingAgentDecision,
    memory: SchedulingAgentMemory,
    *,
    current_state: SchedulingAgentSessionState,
) -> SchedulingAgentDecision:
    if decision.turn.action == SchedulingAgentAction.SELECT_SLOT:
        return _execute_select_slot_action(decision, memory)
    if decision.turn.action == SchedulingAgentAction.CREATE_APPOINTMENT:
        return _execute_create_appointment_action(
            context,
            decision,
            memory,
            current_state=current_state,
        )
    if decision.turn.action == SchedulingAgentAction.LIST_APPOINTMENTS:
        return _execute_list_appointments_action(context, decision)
    if decision.turn.action != SchedulingAgentAction.OFFER_SLOTS:
        return decision

    service_id = _uuid_from_payload(decision.turn.payload.get("service_id"))
    target_date = _date_from_payload(decision.turn.payload.get("target_date"))
    professional_id = _uuid_from_payload(decision.turn.payload.get("professional_id"))
    preferred_period = _string_or_current(
        decision.turn.payload.get("preferred_period"),
        memory.preferred_period,
    )
    preferred_time = _string_or_current(
        decision.turn.payload.get("preferred_time"),
        memory.preferred_time,
    )
    if service_id is None or target_date is None:
        return _replace_turn(
            decision,
            answer=(
                "Para consultar horários reais, preciso confirmar o serviço e a data. "
                "Pode me dizer essas informações?"
            ),
            state=SchedulingAgentSessionState.COLLECTING,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[*decision.turn.warnings, "scheduling_v2_invalid_slot_payload"],
        )

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        slots = adapter.list_slots(
            service_id,
            target_date,
            professional_id=professional_id,
            limit=100 if preferred_period or preferred_time else 8,
        )
    except Exception:
        return _replace_turn(
            decision,
            answer=(
                "Não consegui consultar a disponibilidade com segurança agora. "
                "Vou chamar atendimento humano para conferir isso com você."
            ),
            state=SchedulingAgentSessionState.NEEDS_HUMAN,
            action=SchedulingAgentAction.REQUEST_HUMAN,
            needs_human=True,
            should_return_control=True,
            warnings=[*decision.turn.warnings, "scheduling_v2_slot_lookup_failed"],
        )

    period_filtered_slots = _filter_slots_by_period(slots, preferred_period)
    if not period_filtered_slots and slots and preferred_period:
        return _replace_turn(
            decision,
            answer="\n".join(
                [
                    (
                        "Não encontrei horários"
                        f"{_period_suffix(preferred_period)} para essa data, "
                        "mas encontrei estas opções em outros períodos:"
                    ),
                    *_format_slot_lines(slots[:8]),
                    (
                        "Alguma dessas opções serve? Pode responder com o número, "
                        "horário ou profissional."
                    ),
                ]
            ),
            state=SchedulingAgentSessionState.OFFERING_SLOTS,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_no_slots_for_period",
                "scheduling_v2_slots_offered",
            ],
            payload={
                **decision.turn.payload,
                "preferred_period": preferred_period,
                "offered_slots": _slot_payloads(
                    slots[:8],
                    service_id,
                    service_name=memory.service_name,
                ),
            },
        )

    slots = period_filtered_slots
    time_filtered_slots = _filter_slots_by_time(slots, preferred_time)
    if preferred_time and not time_filtered_slots and slots:
        selected_slots = slots[:8]
        return _replace_turn(
            decision,
            answer="\n".join(
                [
                    (
                        f"Não encontrei horário exatamente às {preferred_time} "
                        "para essa data, mas encontrei estas opções próximas:"
                    ),
                    *_format_slot_lines(selected_slots),
                    (
                        "Alguma dessas opções serve? Pode responder com o número, "
                        "horário ou profissional."
                    ),
                ]
            ),
            state=SchedulingAgentSessionState.OFFERING_SLOTS,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_no_exact_time",
                "scheduling_v2_slots_offered",
            ],
            payload={
                **decision.turn.payload,
                "preferred_period": preferred_period,
                "preferred_time": preferred_time,
                "offered_slots": _slot_payloads(
                    selected_slots,
                    service_id,
                    service_name=memory.service_name,
                ),
            },
        )
    if time_filtered_slots:
        slots = time_filtered_slots

    if not slots:
        return _replace_turn(
            decision,
            answer=(
                "Não encontrei horários disponíveis para essa data"
                f"{_period_suffix(preferred_period)}. "
                "Você prefere tentar outro dia ou outro período?"
            ),
            state=SchedulingAgentSessionState.COLLECTING,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[*decision.turn.warnings, "scheduling_v2_no_slots"],
            payload={
                **decision.turn.payload,
                "preferred_period": preferred_period,
                "preferred_time": preferred_time,
                "offered_slots": [],
            },
        )

    selected_slots = slots[:8]
    return _replace_turn(
        decision,
        answer="\n".join(
            [
                "Encontrei estes horários disponíveis:",
                *_format_slot_lines(selected_slots),
                (
                    "Qual opção você prefere?"
                ),
            ]
        ),
        state=SchedulingAgentSessionState.OFFERING_SLOTS,
        action=SchedulingAgentAction.ASK_USER,
        warnings=[*decision.turn.warnings, "scheduling_v2_slots_offered"],
        payload={
            **decision.turn.payload,
            "preferred_period": preferred_period,
            "preferred_time": preferred_time,
            "offered_slots": [
                *_slot_payloads(
                    selected_slots,
                    service_id,
                    service_name=memory.service_name,
                ),
            ],
        },
    )


def _execute_list_appointments_action(
    context: AgentTurnContext,
    decision: SchedulingAgentDecision,
) -> SchedulingAgentDecision:
    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        appointments = _appointment_payloads(
            adapter.list_customer_confirmed_appointments(
                starts_from=datetime.now(UTC),
                limit=10,
            )
        )
    except Exception:
        return _replace_turn(
            decision,
            answer=(
                "Não consegui consultar seus agendamentos com segurança agora. "
                "Vou chamar atendimento humano para conferir isso com você."
            ),
            state=SchedulingAgentSessionState.NEEDS_HUMAN,
            action=SchedulingAgentAction.REQUEST_HUMAN,
            needs_human=True,
            should_return_control=True,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_status_lookup_failed",
            ],
        )

    target_date = _date_from_payload(decision.turn.payload.get("target_date"))
    if target_date is None:
        target_date = _extract_target_date(
            context.inbound_message.content,
            current_date=datetime.now(ZoneInfo(_agent_timezone(context))).date(),
        )
    if target_date is not None:
        appointments = [
            item
            for item in appointments
            if _appointment_date(item) == target_date
        ]

    if not appointments:
        return _replace_turn(
            decision,
            answer=(
                "Não encontrei agendamentos confirmados futuros vinculados a este "
                "atendimento. Se você acredita que existe um agendamento, posso chamar "
                "um atendente humano para conferir."
            ),
            state=SchedulingAgentSessionState.COMPLETED,
            action=SchedulingAgentAction.LIST_APPOINTMENTS,
            needs_human=False,
            should_return_control=True,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_status_no_appointments",
            ],
            payload={**decision.turn.payload, "offered_appointments": []},
        )

    if len(appointments) == 1:
        answer = (
            "Encontrei este agendamento confirmado:\n"
            f"{_format_selected_appointment(appointments[0])}"
        )
    else:
        answer = "\n".join(
            [
                "Encontrei estes agendamentos confirmados:",
                *_format_appointment_option_lines(appointments),
            ]
        )

    return _replace_turn(
        decision,
        answer=answer,
        state=SchedulingAgentSessionState.COMPLETED,
        action=SchedulingAgentAction.LIST_APPOINTMENTS,
        needs_human=False,
        should_return_control=True,
        warnings=[*decision.turn.warnings, "scheduling_v2_status_answered"],
        payload={**decision.turn.payload, "offered_appointments": appointments},
    )


def _execute_select_slot_action(
    decision: SchedulingAgentDecision,
    memory: SchedulingAgentMemory,
) -> SchedulingAgentDecision:
    selected_slot = _slot_from_selection_payload(
        decision.turn.payload,
        memory.offered_slots,
    )
    if selected_slot is None:
        return _replace_turn(
            decision,
            answer=(
                "Não consegui identificar com segurança qual horário você escolheu. "
                "Pode me dizer o número da opção ou o horário?"
            ),
            state=SchedulingAgentSessionState.OFFERING_SLOTS,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[*decision.turn.warnings, "scheduling_v2_slot_selection_unclear"],
        )

    return _replace_turn(
        decision,
        answer=(
            "Posso confirmar este horário para você?\n"
            f"{_format_selected_slot(selected_slot, service_name=memory.service_name)}\n"
            "Se estiver tudo certo, responda “sim, pode confirmar”."
        ),
        state=SchedulingAgentSessionState.AWAITING_CONFIRMATION,
        action=SchedulingAgentAction.ASK_USER,
        warnings=[*decision.turn.warnings, "scheduling_v2_slot_selected"],
        payload={**decision.turn.payload, "selected_slot": selected_slot},
    )


def _execute_create_appointment_action(
    context: AgentTurnContext,
    decision: SchedulingAgentDecision,
    memory: SchedulingAgentMemory,
    *,
    current_state: SchedulingAgentSessionState,
) -> SchedulingAgentDecision:
    if current_state != SchedulingAgentSessionState.AWAITING_CONFIRMATION:
        return _replace_turn(
            decision,
            answer=(
                "Antes de confirmar, preciso validar o serviço, a data e um horário "
                "disponível. Pode me dizer o que deseja agendar?"
            ),
            state=SchedulingAgentSessionState.COLLECTING,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_create_without_confirmation_state",
            ],
        )

    selected_slot = _selected_slot_for_creation(decision.turn.payload, memory)
    if selected_slot is None:
        return _replace_turn(
            decision,
            answer=(
                "Antes de confirmar, preciso que você escolha um dos horários "
                "disponíveis. Pode me dizer o número da opção ou o horário?"
            ),
            state=SchedulingAgentSessionState.OFFERING_SLOTS,
            action=SchedulingAgentAction.ASK_USER,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_missing_selected_slot",
            ],
        )

    service_id = _uuid_from_payload(selected_slot.get("service_id"))
    professional_id = _uuid_from_payload(selected_slot.get("professional_id"))
    starts_at = _datetime_from_payload(selected_slot.get("starts_at"))
    timezone = str(selected_slot.get("timezone") or "").strip()
    if (
        service_id is None
        or professional_id is None
        or starts_at is None
        or not timezone
    ):
        return _replace_turn(
            decision,
            answer=(
                "Não consegui validar todos os dados desse horário com segurança. "
                "Vou chamar atendimento humano para conferir antes de marcar."
            ),
            state=SchedulingAgentSessionState.NEEDS_HUMAN,
            action=SchedulingAgentAction.REQUEST_HUMAN,
            needs_human=True,
            should_return_control=True,
            warnings=[
                *decision.turn.warnings,
                "scheduling_v2_invalid_selected_slot",
            ],
        )

    adapter = GuildBoxSchedulingAdapter(
        context.db,
        context.company,
        customer=context.customer,
        conversation=context.conversation,
        owner_agent=context.agent,
        confirmation_message=context.inbound_message,
    )
    try:
        reservation_request = adapter.reservation_request(
            service_id=service_id,
            professional_id=professional_id,
            starts_at=starts_at,
            timezone=timezone,
            notes=memory.notes,
            idempotency_key=context.inbound_message.id,
        )
        appointment = adapter.create_reservation(reservation_request)
    except Exception:
        return _replace_turn(
            decision,
            answer=(
                "Não consegui confirmar esse horário com segurança agora. "
                "Vou chamar atendimento humano para conferir sua reserva."
            ),
            state=SchedulingAgentSessionState.NEEDS_HUMAN,
            action=SchedulingAgentAction.REQUEST_HUMAN,
            needs_human=True,
            should_return_control=True,
            warnings=[*decision.turn.warnings, "scheduling_v2_create_failed"],
        )

    appointment_id = str(appointment.id)
    return _replace_turn(
        decision,
        answer=(
            "Pronto, agendamento confirmado:\n"
            f"{_format_selected_slot(selected_slot, service_name=memory.service_name)}\n"
            "Se precisar mudar algo depois, é só chamar."
        ),
        state=SchedulingAgentSessionState.COMPLETED,
        action=SchedulingAgentAction.RETURN_TO_PRIMARY_AGENT,
        needs_human=False,
        should_return_control=True,
        warnings=[*decision.turn.warnings, "scheduling_v2_appointment_created"],
        payload={
            **decision.turn.payload,
            "selected_slot": selected_slot,
            "appointment_id": appointment_id,
        },
    )


def _memory_after_decision(
    memory: SchedulingAgentMemory,
    decision: SchedulingAgentDecision,
) -> SchedulingAgentMemory:
    payload = decision.turn.payload
    offered_slots = payload.get("offered_slots")
    selected_slot = payload.get("selected_slot")
    offered_appointments = payload.get("offered_appointments")
    selected_appointment = payload.get("selected_appointment")
    return SchedulingAgentMemory(
        service_id=_string_or_current(payload.get("service_id"), memory.service_id),
        service_name=_string_or_current(payload.get("service_name"), memory.service_name),
        target_date=_date_from_payload(payload.get("target_date")) or memory.target_date,
        preferred_period=_string_or_current(
            payload.get("preferred_period"),
            memory.preferred_period,
        ),
        preferred_time=_string_or_current(
            payload.get("preferred_time"),
            memory.preferred_time,
        ),
        professional_name=_string_or_current(
            payload.get("professional_name"),
            memory.professional_name,
        ),
        customer_name=memory.customer_name,
        notes=_string_or_current(payload.get("notes"), memory.notes),
        offered_slots=offered_slots if isinstance(offered_slots, list) else memory.offered_slots,
        selected_slot=selected_slot if isinstance(selected_slot, dict) else memory.selected_slot,
        offered_appointments=(
            offered_appointments
            if isinstance(offered_appointments, list)
            else memory.offered_appointments
        ),
        selected_appointment=(
            selected_appointment
            if isinstance(selected_appointment, dict)
            else memory.selected_appointment
        ),
        appointment_id=_string_or_current(payload.get("appointment_id"), memory.appointment_id),
        updated_at=memory.updated_at,
    )


def _replace_turn(
    decision: SchedulingAgentDecision,
    *,
    answer: str,
    state: SchedulingAgentSessionState,
    action: SchedulingAgentAction,
    needs_human: bool | None = None,
    should_return_control: bool | None = None,
    warnings: list[str] | None = None,
    payload: dict | None = None,
) -> SchedulingAgentDecision:
    return SchedulingAgentDecision(
        turn=SchedulingAgentTurn(
            answer=answer,
            state=state,
            action=action,
            needs_human=(
                decision.turn.needs_human if needs_human is None else needs_human
            ),
            should_return_control=(
                decision.turn.should_return_control
                if should_return_control is None
                else should_return_control
            ),
            warnings=warnings if warnings is not None else decision.turn.warnings,
            payload=payload if payload is not None else decision.turn.payload,
        ),
        system_prompt=decision.system_prompt,
        host_contract=decision.host_contract,
    )


def _uuid_from_payload(value: object) -> uuid.UUID | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return uuid.UUID(value.strip())
    except ValueError:
        return None


def _date_from_payload(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _datetime_from_payload(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return None


def _string_or_current(value: object, current: str | None) -> str | None:
    if not isinstance(value, str):
        return current
    cleaned = value.strip()
    return cleaned or current


def _apply_planner_signal(
    memory: SchedulingAgentMemory,
    signal,
    services: list[dict],
    *,
    current_date: date,
) -> SchedulingAgentMemory:
    """Preenche a memória com os trechos extraídos pelo planner, antes dos detectores."""
    matched_service = _match_service(signal.service_text, services) if signal.service_text else None
    target_date = (
        _extract_target_date(signal.date_text, current_date=current_date)
        if signal.date_text
        else None
    )
    preferred_period = _extract_period(signal.period) if signal.period else None
    preferred_time = _extract_time(signal.time_text) if signal.time_text else None
    return replace(
        memory,
        service_id=matched_service["id"] if matched_service else memory.service_id,
        service_name=matched_service["name"] if matched_service else memory.service_name,
        target_date=target_date or memory.target_date,
        preferred_period=preferred_period or memory.preferred_period,
        preferred_time=preferred_time or memory.preferred_time,
    )


def _augment_memory_from_message(
    memory: SchedulingAgentMemory,
    message: str,
    services: list[dict],
    *,
    current_date: date,
) -> SchedulingAgentMemory:
    matched_service = _match_service(message, services)
    target_date = _extract_target_date(message, current_date=current_date)
    preferred_period = _extract_period(message)
    preferred_time = _extract_time(message)

    return SchedulingAgentMemory(
        service_id=(
            matched_service["id"]
            if matched_service is not None
            else memory.service_id
        ),
        service_name=(
            matched_service["name"]
            if matched_service is not None
            else memory.service_name
        ),
        target_date=target_date or memory.target_date,
        preferred_period=preferred_period or memory.preferred_period,
        preferred_time=preferred_time or memory.preferred_time,
        professional_name=memory.professional_name,
        customer_name=memory.customer_name,
        notes=memory.notes,
        offered_slots=memory.offered_slots,
        selected_slot=memory.selected_slot,
        offered_appointments=memory.offered_appointments,
        selected_appointment=memory.selected_appointment,
        appointment_id=memory.appointment_id,
        updated_at=memory.updated_at,
    )


def _match_service(message: str, services: list[dict]) -> dict | None:
    normalized_message = _normalize_for_match(message)
    message_tokens = set(_meaningful_tokens(normalized_message))
    if not normalized_message or not message_tokens:
        return None

    scored: list[tuple[float, dict]] = []
    for service in services:
        service_id = str(service.get("id") or "").strip()
        service_name = str(service.get("name") or service.get("title") or "").strip()
        if not service_id or not service_name:
            continue
        normalized_name = _normalize_for_match(service_name)
        service_tokens = set(_meaningful_tokens(normalized_name))
        if not service_tokens:
            continue

        score = 0.0
        if normalized_name in normalized_message:
            score += 1.4
        if normalized_message in normalized_name:
            score += 0.8
        overlap = service_tokens & message_tokens
        score += len(overlap) / max(len(service_tokens), 1)
        if len(overlap) >= 2:
            score += 0.35
        elif any(len(token) >= 5 for token in overlap):
            score += 0.3
        if score >= 0.72:
            scored.append((score, {**service, "id": service_id, "name": service_name}))

    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.15:
        return None
    return scored[0][1]


def _extract_target_date(message: str, *, current_date: date) -> date | None:
    normalized = _normalize_for_match(message)
    if not normalized:
        return None

    if "depois de amanha" in normalized:
        return current_date + timedelta(days=2)
    if "amanha" in normalized:
        return current_date + timedelta(days=1)

    explicit = re.search(
        r"\b(?P<day>\d{1,2})[/-](?P<month>\d{1,2})(?:[/-](?P<year>\d{2,4}))?\b",
        normalized,
    )
    if explicit:
        day = int(explicit.group("day"))
        month = int(explicit.group("month"))
        year_text = explicit.group("year")
        year = current_date.year if year_text is None else int(year_text)
        if year < 100:
            year += 2000
        return _safe_date(year, month, day)

    day_match = re.search(r"\bdia\s+(?P<day>\d{1,2})\b", normalized)
    if day_match:
        day = int(day_match.group("day"))
        parsed = _safe_date(current_date.year, current_date.month, day)
        if parsed is not None and parsed < current_date:
            month = current_date.month + 1
            year = current_date.year + (1 if month > 12 else 0)
            month = 1 if month > 12 else month
            parsed = _safe_date(year, month, day)
        return parsed

    weekdays = {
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
    for label, weekday in weekdays.items():
        if label in normalized:
            days_ahead = (weekday - current_date.weekday()) % 7
            if days_ahead == 0 or "proxima" in normalized or "proximo" in normalized:
                days_ahead = 7 if days_ahead == 0 else days_ahead
            return current_date + timedelta(days=days_ahead)

    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _extract_period(message: str) -> str | None:
    normalized = _normalize_for_match(message)
    # Limite de palavra: "amanha" contém "manha" e não indica período.
    if re.search(r"\b(manha|cedo)\b", normalized):
        return "manha"
    if any(term in normalized for term in ("tarde", "apos almoco", "pos almoco")):
        return "tarde"
    if any(term in normalized for term in ("noite", "fim do dia", "final do dia")):
        return "noite"
    return None


def _extract_time(message: str) -> str | None:
    normalized = _normalize_for_match(message)
    match = re.search(
        r"\b(?:as|umas?|por volta das?)\s+"
        r"(?P<prefix_hour>\d{1,2})(?:(?::|h)(?P<prefix_minute>\d{2})?)?\b",
        normalized,
    )
    if match:
        hour = int(match.group("prefix_hour"))
        minute = int(match.group("prefix_minute") or 0)
        if hour > 23 or minute > 59:
            return None
        return f"{hour:02d}:{minute:02d}"

    match = re.search(
        r"\b(?P<hour>\d{1,2})(?:h(?P<h_minute>\d{2})?|:"
        r"(?P<colon_minute>\d{2})|\s+horas?)\b",
        normalized,
    )
    if not match:
        return None
    hour = int(match.group("hour"))
    minute = int(match.group("h_minute") or match.group("colon_minute") or 0)
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def _filter_slots_by_period(slots: list, preferred_period: str | None) -> list:
    if preferred_period not in scheduling_slots.PERIODS:
        return slots
    start_hour, end_hour = scheduling_slots.PERIODS[preferred_period]
    return [
        slot
        for slot in slots
        if start_hour <= slot.starts_at.astimezone(ZoneInfo(slot.timezone)).hour < end_hour
    ]


def _filter_slots_by_time(slots: list, preferred_time: str | None) -> list:
    if not preferred_time:
        return []
    return [
        slot
        for slot in slots
        if slot.starts_at.astimezone(ZoneInfo(slot.timezone)).strftime("%H:%M")
        == preferred_time
    ]


def _slot_payloads(
    slots: list,
    service_id: uuid.UUID,
    *,
    service_name: str | None = None,
) -> list[dict]:
    return [
        {
            "option": index,
            "service_id": str(service_id),
            "service_name": service_name,
            "professional_id": str(slot.professional_id),
            "professional_name": slot.professional_name,
            "starts_at": slot.starts_at.isoformat(),
            "timezone": slot.timezone,
        }
        for index, slot in enumerate(slots, start=1)
    ]


def _appointment_payloads(appointments: list) -> list[dict]:
    return [
        {
            "option": index,
            "id": str(appointment.id),
            "starts_at": appointment.starts_at.isoformat(),
            "timezone": appointment.timezone,
            "service_name": appointment.service_name,
            "professional_name": appointment.professional_name,
        }
        for index, appointment in enumerate(appointments, start=1)
    ]


def _appointment_date(appointment: dict) -> date | None:
    starts_at = str(appointment.get("starts_at") or "")
    if not starts_at:
        return None
    try:
        return datetime.fromisoformat(starts_at).date()
    except ValueError:
        return None


def _format_appointment_option_lines(appointments: list[dict]) -> list[str]:
    return [
        f"{index}. {_format_selected_appointment(appointment)}"
        for index, appointment in enumerate(appointments, start=1)
    ]


def _format_selected_appointment(appointment: dict) -> str:
    starts_at = str(appointment.get("starts_at") or "")
    label = starts_at
    try:
        parsed = datetime.fromisoformat(starts_at)
        label = parsed.strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        pass
    service_name = str(appointment.get("service_name") or "serviço").strip()
    professional_name = str(appointment.get("professional_name") or "").strip()
    if professional_name:
        return f"{service_name} — {label} com {professional_name}"
    return f"{service_name} — {label}"


def _memory_with_selected_appointment(
    memory: SchedulingAgentMemory,
    selected_appointment: dict,
) -> SchedulingAgentMemory:
    return SchedulingAgentMemory(
        service_id=memory.service_id,
        service_name=memory.service_name,
        target_date=memory.target_date,
        preferred_period=memory.preferred_period,
        preferred_time=memory.preferred_time,
        professional_name=memory.professional_name,
        customer_name=memory.customer_name,
        notes=memory.notes,
        offered_slots=memory.offered_slots,
        selected_slot=memory.selected_slot,
        offered_appointments=memory.offered_appointments,
        selected_appointment=selected_appointment,
        appointment_id=str(selected_appointment.get("id") or memory.appointment_id or ""),
        updated_at=memory.updated_at,
    )


def _is_catalog_question(message: str) -> bool:
    normalized = _normalize_for_match(message)
    return any(
        term in normalized
        for term in (
            "valor",
            "valores",
            "preco",
            "precos",
            "quanto",
            "custa",
            "duracao",
            "demora",
            "tempo",
        )
    )


def _is_available_days_question(message: str) -> bool:
    normalized = _normalize_for_match(message)
    return (
        any(term in normalized for term in ("quais dias", "dias disponiveis"))
        or ("disponiveis" in normalized and "horarios" not in normalized)
    )


def _catalog_service_answer(service: dict, memory: SchedulingAgentMemory) -> str:
    name = str(service.get("name") or memory.service_name or "serviço")
    price = format_price(
        str(service.get("price_mode") or ""),
        service.get("price_amount"),
        str(service.get("currency") or "BRL"),
    )
    parts = [f"{name}: {price}"]
    duration = service.get("duration_minutes")
    if isinstance(duration, int) and duration > 0:
        parts.append(f"duração média de {duration} min")
    description = str(service.get("description") or "").strip()
    if description:
        parts.append(description[:180])

    continuation = ""
    if memory.target_date is not None:
        continuation = (
            f" Quer que eu consulte horários para {memory.target_date.strftime('%d/%m/%Y')}?"
        )
    else:
        continuation = " Se quiser, me diga uma data para eu consultar horários reais."
    return ". ".join(parts) + "." + continuation


def _period_suffix(preferred_period: str | None) -> str:
    if preferred_period not in scheduling_slots.PERIOD_LABELS:
        return ""
    return f" {_normalize_period_label(scheduling_slots.PERIOD_LABELS[preferred_period])}"


def _normalize_period_label(label: str) -> str:
    return label.replace("Pela ", "pela ").replace("À ", "à ")


def _normalize_for_match(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", without_accents).strip()


def _meaningful_tokens(value: str) -> list[str]:
    stopwords = {
        "a",
        "as",
        "com",
        "da",
        "de",
        "do",
        "e",
        "eu",
        "o",
        "os",
        "para",
        "pra",
        "pro",
        "quero",
        "um",
        "uma",
    }
    return [
        token
        for token in re.findall(r"[a-z0-9]+", value)
        if len(token) >= 3 and token not in stopwords
    ]


def _agent_timezone(context: AgentTurnContext) -> str:
    timezone = str(getattr(context.agent, "timezone", "") or "").strip()
    try:
        ZoneInfo(timezone)
    except Exception:
        return "America/Fortaleza"
    return timezone


def _select_offered_slot(message: str, slots: list[dict]) -> dict | None:
    normalized = message.strip().casefold()
    if not normalized:
        return None

    if normalized.isdigit():
        option = int(normalized)
        for slot in slots:
            if slot.get("option") == option:
                return slot

    mentioned_professionals = {
        str(slot.get("professional_name") or "").casefold()
        for slot in slots
        if str(slot.get("professional_name") or "").strip()
        and str(slot.get("professional_name") or "").casefold() in normalized
    }

    if mentioned_professionals:
        for slot in slots:
            professional = str(slot.get("professional_name") or "").casefold()
            if professional not in mentioned_professionals:
                continue
            starts_at = str(slot.get("starts_at") or "")
            hour = starts_at[11:16] if len(starts_at) >= 16 else ""
            if not hour or hour in normalized or len(slots) == 1:
                return slot
        return None

    for slot in slots:
        starts_at = str(slot.get("starts_at") or "")
        hour = starts_at[11:16] if len(starts_at) >= 16 else ""
        if hour and hour in normalized:
            return slot
    return None


def _select_offered_appointment(
    message: str,
    appointments: list[dict],
) -> dict | None:
    normalized = _normalize_for_match(message)
    if not normalized:
        return None

    if normalized.isdigit():
        option = int(normalized)
        for appointment in appointments:
            if appointment.get("option") == option:
                return appointment

    mentioned_professionals = {
        _normalize_for_match(str(item.get("professional_name") or ""))
        for item in appointments
        if str(item.get("professional_name") or "").strip()
        and _normalize_for_match(str(item.get("professional_name") or "")) in normalized
    }
    mentioned_services = {
        _normalize_for_match(str(item.get("service_name") or ""))
        for item in appointments
        if str(item.get("service_name") or "").strip()
        and _normalize_for_match(str(item.get("service_name") or "")) in normalized
    }
    preferred_time = _extract_time(message)
    target_date = _date_from_free_text(message)

    candidates = appointments
    if mentioned_professionals:
        candidates = [
            item
            for item in candidates
            if _normalize_for_match(str(item.get("professional_name") or ""))
            in mentioned_professionals
        ]
    if mentioned_services:
        candidates = [
            item
            for item in candidates
            if _normalize_for_match(str(item.get("service_name") or ""))
            in mentioned_services
        ]
    if target_date is not None:
        candidates = [
            item
            for item in candidates
            if _appointment_date(item) == target_date
        ]
    if preferred_time:
        candidates = [
            item
            for item in candidates
            if str(item.get("starts_at") or "")[11:16] == preferred_time
        ]

    if len(candidates) == 1:
        return candidates[0]
    return None


def _date_from_free_text(message: str) -> date | None:
    explicit = re.search(
        r"\b(?P<day>\d{1,2})[/-](?P<month>\d{1,2})(?:[/-](?P<year>\d{2,4}))?\b",
        _normalize_for_match(message),
    )
    if not explicit:
        return None
    day = int(explicit.group("day"))
    month = int(explicit.group("month"))
    year_text = explicit.group("year")
    year = datetime.now(ZoneInfo("America/Fortaleza")).year if year_text is None else int(year_text)
    if year < 100:
        year += 2000
    return _safe_date(year, month, day)


def _is_confirmation_message(message: str) -> bool:
    normalized = message.strip().casefold()
    if not normalized:
        return False
    direct_confirmations = {
        "sim",
        "s",
        "ok",
        "okay",
        "certo",
        "ta certo",
        "tá certo",
        "fechado",
        "pode",
        "pode ser",
        "pode confirmar",
        "confirmar",
        "confirma",
        "confirmado",
        "pode marcar",
        "manda ver",
        "vamos",
    }
    if normalized in direct_confirmations:
        return True
    if any(
        phrase in normalized
        for phrase in (
            "pode confirmar",
            "pode prosseguir",
            "pode marcar",
            "pode agendar",
            "quero confirmar",
            "confirmo",
            "está correto",
            "esta correto",
            "tudo certo",
        )
    ):
        return True
    return False


def _is_negative_confirmation_message(message: str) -> bool:
    normalized = _normalize_for_match(message)
    return any(
        phrase in normalized
        for phrase in (
            "nao",
            "nao cancelar",
            "nao quero cancelar",
            "deixa como esta",
            "mantem",
            "manter",
        )
    )


def _is_cancel_confirmation_message(message: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", " ", _normalize_for_match(message)).strip()
    return any(
        phrase in normalized
        for phrase in (
            "sim cancelar",
            "pode cancelar",
            "confirmo o cancelamento",
            "quero cancelar",
            "cancele",
            "cancela",
        )
    )


def _is_real_appointment_cancel_request(message: str) -> bool:
    normalized = _normalize_for_match(message)
    if not any(term in normalized for term in ("cancelar", "cancele", "cancela")):
        return False
    if not any(
        term in normalized
        for term in ("agendamento", "horario", "reserva", "marcacao")
    ):
        return False
    if any(
        phrase in normalized
        for phrase in (
            "tentativa",
            "nao quero mais agendar",
            "desistir de agendar",
        )
    ):
        return False
    return True


def _is_appointment_status_request(message: str, intent: AgentIntent) -> bool:
    if intent == AgentIntent.APPOINTMENT_STATUS_QUESTION:
        return True
    normalized = _normalize_for_match(message)
    return any(
        re.search(pattern, normalized)
        for pattern in (
            r"\bquais\s+(agendamentos|horarios|reservas)\s+(eu\s+)?tenho\b",
            r"\bquais\s+(os\s+)?que\s+eu\s+tenho\s+(ja\s+)?agendad[oa]s?\b",
            r"\b(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
            r"\btenho\s+(algum\s+)?(agendamento|horario|reserva)\b",
            r"\blistar\s+(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
            r"\bver\s+(meus|minhas)\s+(agendamentos|horarios|reservas)\b",
        )
    )


def _slot_from_selection_payload(payload: dict, slots: list[dict]) -> dict | None:
    option = payload.get("option")
    if isinstance(option, int):
        for slot in slots:
            if slot.get("option") == option:
                return slot
    if isinstance(option, str) and option.strip().isdigit():
        return _slot_from_selection_payload({"option": int(option.strip())}, slots)

    starts_at = str(payload.get("starts_at") or "").strip()
    professional_id = str(payload.get("professional_id") or "").strip()
    professional_name = str(payload.get("professional_name") or "").strip().casefold()
    for slot in slots:
        slot_starts_at = str(slot.get("starts_at") or "")
        slot_professional_id = str(slot.get("professional_id") or "")
        slot_professional_name = str(slot.get("professional_name") or "").casefold()
        starts_match = bool(starts_at) and (
            slot_starts_at == starts_at or slot_starts_at.startswith(starts_at)
        )
        professional_match = (
            bool(professional_id)
            and slot_professional_id == professional_id
            or bool(professional_name)
            and professional_name == slot_professional_name
        )
        if starts_match and (not professional_id and not professional_name):
            return slot
        if professional_match and (not starts_at or starts_match):
            return slot
    return None


def _selected_slot_for_creation(
    payload: dict,
    memory: SchedulingAgentMemory,
) -> dict | None:
    selected_slot = payload.get("selected_slot")
    if isinstance(selected_slot, dict):
        return selected_slot
    return memory.selected_slot


def _selected_slot_service_name(
    slot: dict,
    memory: SchedulingAgentMemory,
) -> str | None:
    service_name = str(slot.get("service_name") or "").strip()
    return service_name or memory.service_name


def _format_selected_slot(slot: dict, *, service_name: str | None = None) -> str:
    starts_at = str(slot.get("starts_at") or "")
    label = starts_at
    try:
        parsed = datetime.fromisoformat(starts_at)
        label = parsed.strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        pass
    professional = str(slot.get("professional_name") or "").strip()
    schedule_label = f"{label} com {professional}" if professional else label
    service = str(service_name or slot.get("service_name") or "").strip()
    if service:
        return f"{service} — {schedule_label}"
    return schedule_label


def _format_slot_lines(slots: list) -> list[str]:
    return [
        (
            f"{index}. {slot.starts_at.strftime('%d/%m às %H:%M')} "
            f"com {slot.professional_name}"
        )
        for index, slot in enumerate(slots, start=1)
    ]


def appointment_capability_for_settings() -> AppointmentCapability | AppointmentCapabilityV2:
    settings = get_settings()
    if settings.scheduling_engine_version == "v2":
        return AppointmentCapabilityV2()
    return AppointmentCapability()


def _available_services(context: AgentTurnContext) -> list[dict]:
    """Serviços agendáveis do Agent lidos pelo único caminho do catálogo (spec 0006 §5)."""
    items = [
        item
        for item in catalog_lookup.lookup(
            context.db,
            context.company,
            context.agent,
            catalog_lookup.CatalogLookupQuery(text=None, kind="service", limit=None),
        )
        if item.requires_scheduling
        and item.duration_minutes
        and item.availability != AvailabilityStatus.UNAVAILABLE
    ]
    return [
        {
            "id": str(item.knowledge_id),
            "name": item.name,
            "description": item.description,
            "price_mode": item.price_mode,
            "price_amount": str(item.price_amount) if item.price_amount is not None else None,
            "currency": item.currency,
            "duration_minutes": item.duration_minutes,
        }
        for item in _deduplicate_services_by_name(context, items)
    ]


def _deduplicate_services_by_name(
    context: AgentTurnContext, items: list[catalog_lookup.CatalogLookupItem]
) -> list[catalog_lookup.CatalogLookupItem]:
    """Uma opção por nome; prefere mais profissionais vinculados e, depois, a mais recente.

    Só consulta o banco quando há nomes repetidos (ex.: duas Bases demo com
    "Barba completa" associadas ao mesmo Agent).
    """
    groups: dict[str, list[catalog_lookup.CatalogLookupItem]] = {}
    for item in items:
        groups.setdefault(item.name.casefold().strip() or str(item.knowledge_id), []).append(item)
    selected: list[catalog_lookup.CatalogLookupItem] = []
    for group in groups.values():
        if len(group) == 1:
            selected.append(group[0])
            continue
        created = dict(
            context.db.execute(
                select(Knowledge.id, Knowledge.created_at).where(
                    Knowledge.company_id == context.company.id,
                    Knowledge.id.in_([item.knowledge_id for item in group]),
                )
            ).all()
        )
        selected.append(
            max(
                group,
                key=lambda item: (
                    len(
                        scheduling_repository.list_professionals_for_service(
                            context.db, context.company.id, item.knowledge_id
                        )
                    ),
                    created[item.knowledge_id].isoformat(),
                ),
            )
        )
    return sorted(selected, key=lambda item: (item.name.casefold(), str(item.knowledge_id)))
