"""Contratos internos da fundação de agendamentos."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.scheduling.models import AppointmentSource, AppointmentStatus


def _timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Informe um fuso horário IANA válido.") from exc
    return value


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Informe data e hora com fuso horário.")
    return value


def _clean_required(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("O texto não pode ficar vazio.")
    return value


class SchedulableServiceOut(BaseModel):
    id: uuid.UUID
    knowledge_base_id: uuid.UUID
    name: str
    description: str | None
    price_mode: str
    price_amount: Decimal | None
    currency: str
    duration_minutes: int


class ProfessionalServiceAssignment(BaseModel):
    service_id: uuid.UUID
    duration_override_minutes: int | None = Field(default=None, gt=0, le=525600)


class ProfessionalServicesUpdate(BaseModel):
    services: list[ProfessionalServiceAssignment] = Field(max_length=100)

    @field_validator("services")
    @classmethod
    def unique_services(
        cls, value: list[ProfessionalServiceAssignment]
    ) -> list[ProfessionalServiceAssignment]:
        if len({item.service_id for item in value}) != len(value):
            raise ValueError("Não repita serviços para o mesmo profissional.")
        return value


class AvailabilityRuleInput(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    effective_from: date | None = None
    effective_until: date | None = None

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("O início da janela deve ser anterior ao fim.")
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_from > self.effective_until
        ):
            raise ValueError("O período de vigência está invertido.")
        return self


class ProfessionalAvailabilityUpdate(BaseModel):
    rules: list[AvailabilityRuleInput] = Field(max_length=100)


class ProfessionalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    timezone: str = Field(default="America/Fortaleza", min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return _timezone(value)


class ProfessionalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    active: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return _timezone(value) if value is not None else None

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Os campos informados não podem ser nulos.")
        return self


class ProfessionalServiceOut(BaseModel):
    service_id: uuid.UUID
    service_name: str
    duration_minutes: int
    duration_override_minutes: int | None


class AvailabilityRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    weekday: int
    start_time: time
    end_time: time
    effective_from: date | None
    effective_until: date | None
    active: bool


class ProfessionalOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    timezone: str
    active: bool
    services: list[ProfessionalServiceOut]
    availability_rules: list[AvailabilityRuleOut]
    created_at: datetime
    updated_at: datetime


class AvailabilityBlockCreate(BaseModel):
    professional_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_aware(cls, value: datetime) -> datetime:
        return _aware(value)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.starts_at >= self.ends_at:
            raise ValueError("O início do bloqueio deve ser anterior ao fim.")
        return self


class AvailabilityBlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    professional_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None
    created_at: datetime


class AppointmentManualCreate(BaseModel):
    service_id: uuid.UUID
    professional_id: uuid.UUID
    starts_at: datetime
    customer_name: str = Field(min_length=1, max_length=255)
    customer_contact: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)
    idempotency_key: uuid.UUID

    @field_validator("starts_at")
    @classmethod
    def require_aware(cls, value: datetime) -> datetime:
        return _aware(value)

    @field_validator("customer_name")
    @classmethod
    def clean_customer_name(cls, value: str) -> str:
        return _clean_required(value)

    @field_validator("customer_contact", "notes")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class AppointmentCancel(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        return _clean_required(value)


class AppointmentItemOut(BaseModel):
    id: uuid.UUID
    service_id: uuid.UUID | None
    service_name: str
    quantity: int
    duration_minutes: int
    unit_price: Decimal | None
    currency: str


class AppointmentOut(BaseModel):
    id: uuid.UUID
    professional_id: uuid.UUID
    customer_id: uuid.UUID | None
    conversation_id: uuid.UUID | None
    starts_at: datetime
    ends_at: datetime
    timezone: str
    status: AppointmentStatus
    source: AppointmentSource
    customer_name: str
    customer_contact: str | None
    channel_type: str | None = None
    channel_name: str | None = None
    channel_label: str | None = None
    professional_name: str
    notes: str | None
    items: list[AppointmentItemOut]
    confirmed_at: datetime
    cancelled_at: datetime | None
    cancelled_by_user_id: uuid.UUID | None
    cancellation_reason: str | None
    created_at: datetime


class AppointmentCreateCommand(BaseModel):
    """Comando já confirmado; IDs e valores ainda serão validados pelo servidor."""

    service_id: uuid.UUID
    professional_id: uuid.UUID
    starts_at: datetime
    timezone: str = Field(min_length=1, max_length=64)
    customer_name: str = Field(min_length=1, max_length=255)
    customer_contact: str | None = Field(default=None, max_length=255)
    customer_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    created_by_agent_id: uuid.UUID | None = None
    confirmation_message_id: uuid.UUID | None = None
    source: AppointmentSource
    notes: str | None = Field(default=None, max_length=5000)
    idempotency_key: uuid.UUID | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Informe um fuso horário IANA válido.") from exc
        return value

    @field_validator("starts_at")
    @classmethod
    def require_aware_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("starts_at precisa conter um fuso horário.")
        return value

    @field_validator("customer_name")
    @classmethod
    def clean_customer_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome do cliente.")
        return value

    @model_validator(mode="after")
    def validate_author(self) -> Self:
        if self.source is AppointmentSource.AGENT:
            required = {
                "created_by_agent_id": self.created_by_agent_id,
                "customer_id": self.customer_id,
                "conversation_id": self.conversation_id,
                "confirmation_message_id": self.confirmation_message_id,
            }
            missing = [field for field, value in required.items() if value is None]
            if missing:
                raise ValueError(
                    "Agendamentos do agente exigem conversa, cliente, agente e "
                    "mensagem explícita de confirmação."
                )
        elif self.created_by_user_id is None:
            raise ValueError("Agendamentos manuais exigem created_by_user_id.")
        return self


class AvailableSlot(BaseModel):
    professional_id: uuid.UUID
    professional_name: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    duration_minutes: int
