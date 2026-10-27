"""Contratos de entrada e saída do módulo de Funcionários Virtuais."""

import uuid
from datetime import datetime, time
from enum import StrEnum
from typing import Annotated, Any, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.agents.models import (
    AgentChangeRequestStatus,
    AgentStatus,
    EmojiUsage,
    OutsideHoursBehavior,
)
from app.companies.profile import PROFILE_FIELDS

RuleText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
# Campos do Agent que o onboarding (seção `agent_behavior`) pode preencher.
AGENT_BEHAVIOR_FIELDS: tuple[str, ...] = (
    "communication_tone",
    "emoji_usage",
    "disclosure",
    "handoff_rules",
    "forbidden_topics",
    "never_promise",
)

BehaviorItem = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
ProfileFieldName = Annotated[str, StringConstraints(strip_whitespace=True)]
AvatarId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^icon-[a-z0-9-]+$",
    ),
]


class Weekday(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


class TimeWindow(BaseModel):
    """Intervalo de atendimento dentro de um mesmo dia."""

    start: time
    end: time

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.start >= self.end:
            raise ValueError("O início do intervalo deve ser anterior ao fim.")
        return self


WeeklySchedule = dict[Weekday, list[TimeWindow]]


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Fuso horário IANA inválido.") from exc
    return value


def _validate_profile_fields(fields: list[str]) -> list[str]:
    unknown = [field for field in fields if field not in PROFILE_FIELDS]
    if unknown:
        raise ValueError(f"Campos do Perfil inexistentes: {', '.join(unknown)}.")
    return list(dict.fromkeys(fields))


def _validate_schedule(schedule: WeeklySchedule) -> WeeklySchedule:
    for windows in schedule.values():
        ordered = sorted(windows, key=lambda window: window.start)
        for previous, current in zip(ordered, ordered[1:], strict=False):
            if current.start < previous.end:
                raise ValueError("Os intervalos de um mesmo dia não podem se sobrepor.")
    return schedule


class AgentCreate(BaseModel):
    channel_id: uuid.UUID
    name: str = Field(min_length=1, max_length=255)
    avatar_id: AvatarId = "icon-f-1"
    objective: str = Field(min_length=1, max_length=5000)
    personality: str = Field(min_length=1, max_length=5000)
    communication_tone: str = Field(min_length=1, max_length=255)
    behavior_rules: list[RuleText] = Field(default_factory=list, max_length=50)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    weekly_schedule: WeeklySchedule = Field(default_factory=dict)
    outside_hours_behavior: OutsideHoursBehavior = OutsideHoursBehavior.IGNORE_MESSAGES
    outside_hours_message: str | None = Field(default=None, min_length=1, max_length=2000)
    appointments_enabled: bool = False
    emoji_usage: EmojiUsage = EmojiUsage.FEW
    disclosure: str | None = Field(default=None, min_length=1, max_length=600)
    handoff_rules: list[BehaviorItem] = Field(default_factory=list, max_length=30)
    forbidden_topics: list[BehaviorItem] = Field(default_factory=list, max_length=30)
    never_promise: list[BehaviorItem] = Field(default_factory=list, max_length=30)
    profile_extra_context: str | None = Field(default=None, min_length=1, max_length=1500)
    profile_excluded_fields: list[ProfileFieldName] = Field(default_factory=list)
    # Não persistidos no Agent (spec 0004): Bases iniciais (nulo = Base
    # principal) e run publicado cujo comportamento o formulário aplicou.
    knowledge_base_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    apply_onboarding_run_id: uuid.UUID | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return _validate_timezone(value)

    @field_validator("knowledge_base_ids")
    @classmethod
    def validate_unique_bases(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("Não repita Bases de Conhecimento.")
        return value

    @field_validator("profile_excluded_fields")
    @classmethod
    def validate_profile_fields(cls, value: list[str]) -> list[str]:
        return _validate_profile_fields(value)

    @field_validator("weekly_schedule")
    @classmethod
    def validate_schedule(cls, value: WeeklySchedule) -> WeeklySchedule:
        return _validate_schedule(value)

    @model_validator(mode="after")
    def validate_outside_hours(self) -> Self:
        if (
            self.outside_hours_behavior is OutsideHoursBehavior.AUTOMATIC_REPLY
            and not self.outside_hours_message
        ):
            raise ValueError("A resposta automática fora do horário exige uma mensagem.")
        return self


class AgentUpdate(BaseModel):
    """Edição da configuração publicada. Status possui endpoints próprios."""

    channel_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    avatar_id: AvatarId | None = None
    objective: str | None = Field(default=None, min_length=1, max_length=5000)
    personality: str | None = Field(default=None, min_length=1, max_length=5000)
    communication_tone: str | None = Field(default=None, min_length=1, max_length=255)
    behavior_rules: list[RuleText] | None = Field(default=None, max_length=50)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    weekly_schedule: WeeklySchedule | None = None
    outside_hours_behavior: OutsideHoursBehavior | None = None
    outside_hours_message: str | None = Field(default=None, min_length=1, max_length=2000)
    appointments_enabled: bool | None = None
    emoji_usage: EmojiUsage | None = None
    disclosure: str | None = Field(default=None, min_length=1, max_length=600)
    handoff_rules: list[BehaviorItem] | None = Field(default=None, max_length=30)
    forbidden_topics: list[BehaviorItem] | None = Field(default=None, max_length=30)
    never_promise: list[BehaviorItem] | None = Field(default=None, max_length=30)
    profile_extra_context: str | None = Field(default=None, min_length=1, max_length=1500)
    profile_excluded_fields: list[ProfileFieldName] | None = None
    # Não persistido: marca o comportamento do run publicado como aplicado.
    apply_onboarding_run_id: uuid.UUID | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return _validate_timezone(value) if value is not None else None

    @field_validator(
        "emoji_usage",
        "handoff_rules",
        "forbidden_topics",
        "never_promise",
        "profile_excluded_fields",
    )
    @classmethod
    def reject_null(cls, value):
        # Colunas NOT NULL: para limpar uma lista, envie `[]`.
        if value is None:
            raise ValueError("O valor não pode ser nulo.")
        return value

    @field_validator("profile_excluded_fields")
    @classmethod
    def validate_profile_fields(cls, value: list[str] | None) -> list[str] | None:
        return _validate_profile_fields(value) if value is not None else None

    @field_validator("weekly_schedule")
    @classmethod
    def validate_schedule(cls, value: WeeklySchedule | None) -> WeeklySchedule | None:
        return _validate_schedule(value) if value is not None else None


class AgentProposedChanges(AgentUpdate):
    """Alterações configuráveis, incluindo as bases selecionadas pelo Agent."""

    channel_id: None = None
    # Aplicar comportamento do onboarding é ação do Owner, não proposta.
    apply_onboarding_run_id: None = None
    knowledge_base_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)

    @field_validator("knowledge_base_ids")
    @classmethod
    def validate_unique_bases(
        cls, value: list[uuid.UUID] | None
    ) -> list[uuid.UUID] | None:
        if value is None:
            raise ValueError("Use uma lista vazia para remover todas as bases.")
        if len(value) != len(set(value)):
            raise ValueError("Não repita Bases de Conhecimento.")
        return value


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    channel_id: uuid.UUID
    name: str
    avatar_id: str
    objective: str
    personality: str
    communication_tone: str
    behavior_rules: list[str]
    timezone: str
    weekly_schedule: WeeklySchedule
    outside_hours_behavior: OutsideHoursBehavior
    outside_hours_message: str | None
    appointments_enabled: bool
    emoji_usage: EmojiUsage
    disclosure: str | None
    handoff_rules: list[str]
    forbidden_topics: list[str]
    never_promise: list[str]
    profile_extra_context: str | None
    profile_excluded_fields: list[str]
    config_version: int
    status: AgentStatus
    created_at: datetime
    updated_at: datetime


class AgentChangeRequestCreate(BaseModel):
    changes: AgentProposedChanges

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.changes.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        return self


class AgentChangeRequestReview(BaseModel):
    note: str | None = Field(default=None, min_length=1, max_length=2000)


class AgentChangeRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    agent_id: uuid.UUID
    requested_by_user_id: uuid.UUID | None
    requested_by_name: str
    proposed_changes: dict[str, Any]
    base_config_version: int
    status: AgentChangeRequestStatus
    reviewed_by_user_id: uuid.UUID | None
    reviewed_by_name: str | None
    review_note: str | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AgentSuggestionsOut(BaseModel):
    """Sugestões derivadas do Perfil; `available=false` quando ele está vazio."""

    available: bool
    objective: str | None = None
    personality: str | None = None
    disclosure: str | None = None
    name_examples: list[str] = Field(default_factory=list)
