"""Fachada inicial do Scheduling Agent V2.

Ainda não substitui a V1. Este módulo estabelece o contrato da nova estratégia:
um especialista conversacional que pode assumir temporariamente a conversa e
devolver o controle ao Funcionário Virtual principal ao finalizar.
"""

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.ai.provider import (
    AIProvider,
    AIProviderError,
    ChatMessage,
    build_scheduling_agent_v2_provider,
)
from app.scheduling.agent_v2.prompts import HOST_CONTRACT, SYSTEM_PROMPT
from app.scheduling.agent_v2.types import (
    SchedulingAgentAction,
    SchedulingAgentMemory,
    SchedulingAgentSessionState,
    SchedulingAgentTurn,
)

STATE_OPTIONS = "|".join(item.value for item in SchedulingAgentSessionState)
ACTION_OPTIONS = "|".join(item.value for item in SchedulingAgentAction)


@dataclass(frozen=True)
class SchedulingAgentInput:
    """Entrada host-agnostic para um turno do Scheduling Agent V2."""

    user_message: str
    business_name: str
    session_state: SchedulingAgentSessionState | None = None
    memory: SchedulingAgentMemory = field(default_factory=SchedulingAgentMemory)
    available_services: list[dict[str, Any]] = field(default_factory=list)
    available_slots: list[dict[str, Any]] = field(default_factory=list)
    channel: str | None = None
    locale: str = "pt-BR"
    timezone: str | None = None
    current_date: date | None = None


@dataclass(frozen=True)
class SchedulingAgentDecision:
    """Decisão do especialista; o host transforma isso em mensagem persistida."""

    turn: SchedulingAgentTurn
    system_prompt: str
    host_contract: str


def start_or_continue(
    data: SchedulingAgentInput,
    *,
    provider: AIProvider | None = None,
) -> SchedulingAgentDecision:
    """Retorna uma decisão estruturada para a V2.

    O caminho principal usa um modelo dedicado para decidir a próxima resposta
    em JSON. Se o provedor falhar ou retornar payload inválido, a V2 cai no
    fallback determinístico seguro e mantém a sessão controlada.
    """
    model_decision = _try_model_decision(data, provider=provider)
    if model_decision is not None:
        return model_decision
    return _deterministic_decision(data)


_SPECIALIST_SYSTEM_MESSAGE = (
    "Você é o especialista de agenda do GuildBox. Siga estritamente o contrato "
    "enviado pelo usuário e devolva somente o JSON pedido."
)


def _try_model_decision(
    data: SchedulingAgentInput,
    *,
    provider: AIProvider | None = None,
) -> SchedulingAgentDecision | None:
    try:
        selected_provider = provider or build_scheduling_agent_v2_provider()
        completion = selected_provider.chat(
            [
                ChatMessage("system", _SPECIALIST_SYSTEM_MESSAGE),
                ChatMessage("user", _decision_prompt(data)),
            ]
        )
        payload = json.loads(_strip_code_fence(completion.content))
    except (AIProviderError, ValueError, TypeError, json.JSONDecodeError):
        return None

    turn = _parse_turn(payload)
    if turn is None:
        return None
    return SchedulingAgentDecision(
        turn=turn,
        system_prompt=SYSTEM_PROMPT,
        host_contract=HOST_CONTRACT,
    )


def _deterministic_decision(data: SchedulingAgentInput) -> SchedulingAgentDecision:
    state = data.session_state or SchedulingAgentSessionState.COLLECTING
    message = data.user_message.strip()
    if _is_cancel_request(message):
        return SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer=(
                    "Tudo bem, cancelei esta tentativa de agendamento. "
                    "Vou devolver você ao atendimento normal."
                ),
                state=SchedulingAgentSessionState.CANCELLED,
                action=SchedulingAgentAction.RETURN_TO_PRIMARY_AGENT,
                should_return_control=True,
                warnings=[
                    "scheduling_v2_session_cancelled",
                    "scheduling_v2_model_fallback",
                ],
            ),
            system_prompt=SYSTEM_PROMPT,
            host_contract=HOST_CONTRACT,
        )

    service_names = [
        str(item.get("name") or item.get("title") or "").strip()
        for item in data.available_services
        if str(item.get("name") or item.get("title") or "").strip()
    ]
    if state == SchedulingAgentSessionState.COLLECTING:
        if service_names:
            examples = ", ".join(service_names[:5])
            answer = (
                "Claro, vou cuidar do seu agendamento. Para consultar horários reais, "
                f"me diga o serviço desejado e uma data. Opções disponíveis: {examples}."
            )
        else:
            answer = (
                "Claro, vou cuidar do seu agendamento. Para consultar horários reais, "
                "me diga o que você deseja reservar e a data desejada."
            )
        return SchedulingAgentDecision(
            turn=SchedulingAgentTurn(
                answer=answer,
                state=SchedulingAgentSessionState.COLLECTING,
                action=SchedulingAgentAction.ASK_USER,
                warnings=["scheduling_v2_model_fallback"],
            ),
            system_prompt=SYSTEM_PROMPT,
            host_contract=HOST_CONTRACT,
        )

    return SchedulingAgentDecision(
        turn=SchedulingAgentTurn(
            answer=(
                "Estou com uma tentativa de agendamento aberta. "
                "Quer continuar escolhendo o horário ou cancelar esta tentativa?"
            ),
            state=state,
            action=SchedulingAgentAction.ASK_USER,
            warnings=["scheduling_v2_model_fallback"],
        ),
        system_prompt=SYSTEM_PROMPT,
        host_contract=HOST_CONTRACT,
    )


def _parse_turn(payload: object) -> SchedulingAgentTurn | None:
    if not isinstance(payload, dict):
        return None

    answer = _required_string(payload.get("answer"), max_length=1200)
    if answer is None:
        return None

    try:
        state = SchedulingAgentSessionState(
            _required_string(payload.get("state"), max_length=80) or ""
        )
        action = SchedulingAgentAction(
            _required_string(payload.get("action"), max_length=80) or ""
        )
    except ValueError:
        return None

    needs_human = _optional_bool(payload.get("needs_human"), default=False)
    should_return_control = _optional_bool(
        payload.get("should_return_control"),
        default=state
        in {
            SchedulingAgentSessionState.COMPLETED,
            SchedulingAgentSessionState.CANCELLED,
            SchedulingAgentSessionState.ABANDONED,
            SchedulingAgentSessionState.NEEDS_HUMAN,
        },
    )
    warnings = _string_list(payload.get("warnings"), max_items=5, max_length=80)
    payload_data = payload.get("payload")
    if not isinstance(payload_data, dict):
        payload_data = {}

    return SchedulingAgentTurn(
        answer=answer,
        state=state,
        action=action,
        needs_human=needs_human,
        should_return_control=should_return_control,
        warnings=warnings,
        payload=payload_data,
    )


def _decision_prompt(data: SchedulingAgentInput) -> str:
    return f"""{SYSTEM_PROMPT}

{HOST_CONTRACT}

Responda somente JSON válido, sem markdown, neste formato:
{{
  "answer": "mensagem curta para o cliente",
  "state": "{STATE_OPTIONS}",
  "action": "{ACTION_OPTIONS}",
  "needs_human": false,
  "should_return_control": false,
  "warnings": [],
  "payload": {{}}
}}

Contrato de payload:
- Para "offer_slots", use:
  {{"service_id":"uuid","target_date":"YYYY-MM-DD","professional_id":"uuid|null"}}
- Não use "offer_slots" se não tiver service_id e target_date.
- Para "select_slot", use somente slots que já existam em memória atual
  (`offered_slots`) e envie uma destas chaves no payload:
  {{"option":1}} ou {{"starts_at":"ISO_DATETIME"}} ou
  {{"professional_id":"uuid","starts_at":"ISO_DATETIME"}}.
- Para "create_appointment", use apenas quando o estado atual for
  "awaiting_confirmation", houver `selected_slot` em memória e a mensagem do
  cliente confirmar explicitamente o horário. Não crie agendamento em caso de
  dúvida, mudança de assunto ou confirmação ambígua.
- Para "cancel_appointment", use apenas quando o estado atual for
  "awaiting_confirmation", houver `selected_appointment` em memória e a
  mensagem do cliente confirmar explicitamente o cancelamento.

Contexto estruturado:
- empresa: {data.business_name}
- canal: {data.channel or "não informado"}
- locale: {data.locale}
- timezone: {data.timezone or "não informado"}
- data local atual: {data.current_date.isoformat() if data.current_date else "não informado"}
- estado atual: {(data.session_state or SchedulingAgentSessionState.COLLECTING).value}
- memória atual: {json.dumps(_memory_payload(data.memory), ensure_ascii=False, default=str)}
- serviços disponíveis: {json.dumps(data.available_services[:20], ensure_ascii=False, default=str)}
- slots disponíveis: {json.dumps(data.available_slots[:20], ensure_ascii=False, default=str)}

Mensagem do cliente:
{data.user_message[:2000]}

Decida apenas o próximo turno. Se precisar de disponibilidade real e ela ainda
não foi fornecida em slots disponíveis, peça o dado faltante ou solicite ao host
por ação estruturada; não invente horários.
"""


def _memory_payload(memory: SchedulingAgentMemory) -> dict[str, Any]:
    return {
        "service_id": memory.service_id,
        "service_name": memory.service_name,
        "target_date": memory.target_date.isoformat() if memory.target_date else None,
        "preferred_period": memory.preferred_period,
        "preferred_time": memory.preferred_time,
        "professional_name": memory.professional_name,
        "customer_name": memory.customer_name,
        "notes": memory.notes,
        "offered_slots": memory.offered_slots,
        "selected_slot": memory.selected_slot,
        "offered_appointments": memory.offered_appointments,
        "selected_appointment": memory.selected_appointment,
        "appointment_id": memory.appointment_id,
    }


def _strip_code_fence(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```").strip()
        cleaned = cleaned.removesuffix("```").strip()
    return cleaned


def _required_string(value: object, *, max_length: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned[:max_length] if cleaned else None


def _optional_bool(value: object, *, default: bool) -> bool:
    return value if isinstance(value, bool) else default


def _string_list(value: object, *, max_items: int, max_length: int) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(item.strip()[:max_length])
        if len(result) >= max_items:
            break
    return result


def _is_cancel_request(message: str) -> bool:
    normalized = message.lower()
    return any(
        phrase in normalized
        for phrase in (
            "cancelar",
            "não quero mais",
            "nao quero mais",
            "desistir",
            "deixa pra lá",
            "deixa pra la",
        )
    )
