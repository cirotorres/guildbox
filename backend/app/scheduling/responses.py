"""Mensagens determinísticas do Scheduling Core."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.knowledge.models import CatalogItem, Knowledge, ServiceDetails
from app.scheduling import slots as slot_selector


def no_schedulable_services() -> str:
    return (
        "Eu consigo entender o pedido de agendamento, mas ainda não tenho serviços "
        "agendáveis configurados para marcar horários com segurança. Vou solicitar "
        "atendimento humano para continuar."
    )


def cancelled_draft() -> str:
    return (
        "Tudo bem, cancelei essa tentativa de agendamento. "
        "Quando quiser, posso começar de novo."
    )


def active_draft_reminder(data: dict) -> str:
    service = data.get("service_name") or "um serviço"
    date_text = format_date_for_message(data.get("target_date"))
    if data.get("selected_slot"):
        return (
            f"Oi! Seu agendamento de {service}{date_text} está quase pronto, só "
            "aguardando sua confirmação. Se quiser seguir, pode responder "
            "“sim, pode confirmar”. Se preferir parar, responda “não quero mais”."
        )
    if data.get("offered_slots"):
        return (
            f"Oi! Ainda estou com seu agendamento de {service}{date_text} em andamento. "
            "Você pode escolher uma das opções pelo número, pelo horário ou pelo "
            "profissional. Se preferir parar, responda “não quero mais”."
        )
    return (
        f"Oi! Ainda estou com seu agendamento de {service}{date_text} em andamento. "
        "Me diga a informação que falta ou responda “não quero mais” para cancelar."
    )


def off_topic_draft(data: dict) -> str:
    service = data.get("service_name") or "um serviço"
    date_text = format_date_for_message(data.get("target_date"))
    return (
        f"Tenho um agendamento de {service}{date_text} em aberto. Para não misturar "
        "os assuntos e acabar marcando algo errado, você quer cancelar essa tentativa "
        "de agendamento? Se sim, responda “sim, cancelar”. Se quiser continuar "
        "agendando, responda com a opção, horário ou profissional."
    )


def question_for_missing(
    missing: list[str],
    services: list[tuple[Knowledge, CatalogItem, ServiceDetails]],
) -> str:
    names = ", ".join((knowledge.name or "Servico") for knowledge, _, _ in services[:5])
    if missing == ["service"]:
        return (
            "Claro, posso te ajudar a começar o agendamento. "
            f"Qual serviço você quer marcar? \nTenho estas opções: {names}."
        )
    if missing == ["date"]:
        return (
            "Perfeito. Para qual data você quer marcar? Pode responder de forma "
            "simples, como “amanhã”, “sexta” ou “28/07”."
        )
    return (
        "Claro, consigo te ajudar com o agendamento. Para consultar horários reais, "
        f"preciso do serviço e da data. \nServiços disponíveis: {names}. Pode me dizer, "
        "por exemplo: “corte de cabelo amanhã”."
    )


def invalid_reference() -> str:
    return (
        "Não consegui validar esse serviço ou profissional agora. Para não marcar "
        "algo errado, vou solicitar atendimento humano para continuar."
    )


def no_slots_available() -> str:
    return (
        "Consultei a agenda real e não encontrei horários disponíveis para esse "
        "serviço nessa data. Pode me dizer outra data ou período, como manhã ou "
        "tarde?"
    )


def slot_options(data: dict, offered: list[dict]) -> str:
    lines = [
        f"Encontrei estes horários para {data.get('service_name', 'o serviço')}. "
        "Separei algumas opções disponíveis:"
    ]
    current_period = None
    for index, slot in enumerate(offered, start=1):
        starts_at = datetime.fromisoformat(slot["starts_at"])
        period = slot_selector.slot_period(starts_at, slot["timezone"])
        if period != current_period:
            current_period = period
            if period is not None:
                lines.append(f"{slot_selector.PERIOD_LABELS[period]}:")
        lines.append(
            f"{index}. {format_datetime(starts_at)} com {slot['professional_name']}"
        )
    lines.append(
        "Qual opção você prefere? Pode responder com o número, horário ou profissional."
    )
    return "\n".join(lines)


def confirmation(data: dict) -> str:
    slot = data["selected_slot"]
    starts_at = datetime.fromisoformat(slot["starts_at"])
    return (
        "Posso confirmar o agendamento de "
        f"{data.get('service_name', 'serviço')} com {slot['professional_name']} "
        f"em {format_datetime(starts_at)}? Se estiver tudo certo, responda "
        "“sim, pode confirmar”."
    )


def conflict() -> str:
    return (
        "Esse horário acabou de ficar indisponível antes da confirmação. Vou "
        "consultar novas opções para você."
    )


def confirmed(data: dict, professional_name: str, starts_at: datetime, timezone: str) -> str:
    return (
        "Pronto, Agendamento confirmado: "
        f"{data.get('service_name', 'serviço')} com {professional_name} "
        f"em {format_datetime(starts_at, timezone)}. Se precisar mudar algo depois, "
        "é só chamar o atendimento."
    )


def appointment_not_found(target_date: date | None) -> str:
    date_text = f" para {target_date.strftime('%d/%m/%Y')}" if target_date else ""
    return (
        "Não encontrei um agendamento confirmado"
        f"{date_text} vinculado a este atendimento. Vou chamar atendimento humano "
        "para conferir com segurança."
    )


def appointment_status(service_name: str, professional_name: str, starts_at: datetime) -> str:
    return (
        "Está tudo certo: encontrei seu agendamento confirmado de "
        f"{service_name} com {professional_name} em {format_datetime(starts_at)}."
    )


def format_date_for_message(value: str | None) -> str:
    if not value:
        return ""
    parsed = date.fromisoformat(value)
    return f" para {parsed.strftime('%d/%m/%Y')}"


def format_datetime(value: datetime, timezone: str | None = None) -> str:
    local = value.astimezone(ZoneInfo(timezone or "America/Fortaleza"))
    return local.strftime("%d/%m/%Y às %H:%M")
