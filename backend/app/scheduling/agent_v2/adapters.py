"""Adapters host-agnostic do Scheduling Agent V2.

O especialista conversa por contratos simples. Cada host (GuildBox, GiroBox no
futuro) implementa estes contratos usando seu próprio calendário transacional.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Protocol

from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.conversations.models import Conversation, Customer, Message
from app.scheduling import repository, service
from app.scheduling.models import Appointment, AppointmentSource, AppointmentStatus
from app.scheduling.schemas import AppointmentCreateCommand


@dataclass(frozen=True)
class ReservableItem:
    id: uuid.UUID
    name: str
    description: str | None
    duration_minutes: int
    price_mode: str
    price_amount: Decimal | None
    currency: str


@dataclass(frozen=True)
class ReservableSlot:
    professional_id: uuid.UUID
    professional_name: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    duration_minutes: int


@dataclass(frozen=True)
class AppointmentReservationRequest:
    service_id: uuid.UUID
    professional_id: uuid.UUID
    starts_at: datetime
    timezone: str
    customer_name: str
    customer_contact: str | None
    customer_id: uuid.UUID
    conversation_id: uuid.UUID
    created_by_agent_id: uuid.UUID
    confirmation_message_id: uuid.UUID
    notes: str | None = None
    idempotency_key: uuid.UUID | None = None


@dataclass(frozen=True)
class CancellableAppointment:
    id: uuid.UUID
    starts_at: datetime
    timezone: str
    service_name: str
    professional_name: str


class SchedulingHostAdapter(Protocol):
    """Contrato que o Scheduling Agent V2 espera do host."""

    def list_reservable_items(self) -> list[ReservableItem]:
        """Lista serviços/itens reserváveis no host."""

    def list_slots(
        self,
        service_id: uuid.UUID,
        target_date: date,
        *,
        professional_id: uuid.UUID | None = None,
        limit: int = 20,
    ) -> list[ReservableSlot]:
        """Consulta disponibilidade real para um reservável."""

    def create_reservation(self, data: AppointmentReservationRequest) -> Appointment:
        """Cria uma reserva confirmada no host."""

    def list_customer_confirmed_appointments(
        self,
        *,
        starts_from: datetime,
        limit: int = 10,
    ) -> list[CancellableAppointment]:
        """Lista reservas confirmadas futuras do cliente atual."""

    def cancel_reservation(self, appointment_id: uuid.UUID, *, reason: str) -> Appointment:
        """Cancela uma reserva confirmada do cliente atual."""


class GuildBoxSchedulingAdapter:
    """Adapter V2 para a agenda interna atual do GuildBox."""

    def __init__(
        self,
        db: Session,
        company: Company,
        *,
        customer: Customer,
        conversation: Conversation,
        owner_agent: Agent,
        confirmation_message: Message,
    ) -> None:
        self.db = db
        self.company = company
        self.customer = customer
        self.conversation = conversation
        self.owner_agent = owner_agent
        self.confirmation_message = confirmation_message

    def list_reservable_items(self) -> list[ReservableItem]:
        return [
            ReservableItem(
                id=item.id,
                name=item.name,
                description=item.description,
                duration_minutes=item.duration_minutes,
                price_mode=item.price_mode,
                price_amount=item.price_amount,
                currency=item.currency,
            )
            for item in service.list_schedulable_services(self.db, self.company)
        ]

    def list_slots(
        self,
        service_id: uuid.UUID,
        target_date: date,
        *,
        professional_id: uuid.UUID | None = None,
        limit: int = 20,
    ) -> list[ReservableSlot]:
        return [
            ReservableSlot(
                professional_id=slot.professional_id,
                professional_name=slot.professional_name,
                starts_at=slot.starts_at,
                ends_at=slot.ends_at,
                timezone=slot.timezone,
                duration_minutes=slot.duration_minutes,
            )
            for slot in service.list_available_slots(
                self.db,
                self.company,
                service_id,
                target_date,
                professional_id=professional_id,
                limit=limit,
            )
        ]

    def create_reservation(self, data: AppointmentReservationRequest) -> Appointment:
        return service.create_confirmed_appointment(
            self.db,
            self.company,
            AppointmentCreateCommand(
                service_id=data.service_id,
                professional_id=data.professional_id,
                starts_at=data.starts_at,
                timezone=data.timezone,
                customer_name=data.customer_name,
                customer_contact=data.customer_contact,
                customer_id=data.customer_id,
                conversation_id=data.conversation_id,
                created_by_agent_id=data.created_by_agent_id,
                confirmation_message_id=data.confirmation_message_id,
                source=AppointmentSource.AGENT,
                notes=data.notes,
                idempotency_key=data.idempotency_key,
            ),
        )

    def list_customer_confirmed_appointments(
        self,
        *,
        starts_from: datetime,
        limit: int = 10,
    ) -> list[CancellableAppointment]:
        appointments = repository.list_customer_appointments(
            self.db,
            self.company.id,
            self.customer.id,
            starts_from=starts_from,
            status=AppointmentStatus.CONFIRMED.value,
        )
        result: list[CancellableAppointment] = []
        for appointment in appointments[:limit]:
            items = repository.list_appointment_items(
                self.db,
                self.company.id,
                appointment.id,
            )
            service_name = items[0].service_name_snapshot if items else "serviço"
            result.append(
                CancellableAppointment(
                    id=appointment.id,
                    starts_at=appointment.starts_at,
                    timezone=appointment.timezone,
                    service_name=service_name,
                    professional_name=appointment.professional_name_snapshot,
                )
            )
        return result

    def cancel_reservation(self, appointment_id: uuid.UUID, *, reason: str) -> Appointment:
        appointment = repository.get_appointment_for_company(
            self.db,
            self.company.id,
            appointment_id,
            for_update=True,
        )
        if (
            appointment is None
            or appointment.customer_id != self.customer.id
            or appointment.status != AppointmentStatus.CONFIRMED
        ):
            raise ValueError("appointment_not_cancellable")
        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancelled_at = datetime.now(UTC)
        appointment.cancellation_reason = reason
        self.db.commit()
        self.db.refresh(appointment)
        return appointment

    def reservation_request(
        self,
        *,
        service_id: uuid.UUID,
        professional_id: uuid.UUID,
        starts_at: datetime,
        timezone: str,
        notes: str | None = None,
        idempotency_key: uuid.UUID | None = None,
    ) -> AppointmentReservationRequest:
        """Monta um comando seguro usando o contexto da conversa atual."""
        return AppointmentReservationRequest(
            service_id=service_id,
            professional_id=professional_id,
            starts_at=starts_at,
            timezone=timezone,
            customer_name=self.customer.display_name or "Cliente",
            customer_contact=self.customer.external_username or self.customer.external_customer_id,
            customer_id=self.customer.id,
            conversation_id=self.conversation.id,
            created_by_agent_id=self.owner_agent.id,
            confirmation_message_id=self.confirmation_message.id,
            notes=notes,
            idempotency_key=idempotency_key,
        )
