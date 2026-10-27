"""Contratos públicos das Bases de Conhecimento e associações com Agents."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.knowledge.models import (
    AvailabilityStatus,
    KnowledgeBaseStatus,
    KnowledgeOnboardingRunStatus,
    KnowledgeStatus,
    PolicyCategory,
    PriceMode,
    StructuredKnowledgeIndexStatus,
)


def _clean_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("O nome não pode ficar vazio.")
    return value


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return _clean_name(value)


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    status: KnowledgeBaseStatus | None = None
    # Só aceita `true`: a marca de principal é movida, nunca removida.
    is_primary: Literal[True] | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("O nome não pode ser nulo.")
        return _clean_name(value)

    @field_validator("status", "is_primary")
    @classmethod
    def validate_not_null(
        cls, value: KnowledgeBaseStatus | bool | None
    ) -> KnowledgeBaseStatus | bool | None:
        if value is None:
            raise ValueError("O valor não pode ser nulo.")
        return value

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        return self


class KnowledgeBaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    name: str
    description: str | None
    content_version: int
    structured_index_status: StructuredKnowledgeIndexStatus
    structured_index_version: int | None
    structured_indexed_at: datetime | None
    structured_index_error: str | None = None
    status: KnowledgeBaseStatus
    is_primary: bool
    created_at: datetime
    updated_at: datetime


class AgentKnowledgeBasesUpdate(BaseModel):
    knowledge_base_ids: list[uuid.UUID] = Field(max_length=100)

    @field_validator("knowledge_base_ids")
    @classmethod
    def validate_unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Não repita Bases de Conhecimento.")
        return value


def _required_text(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("O texto não pode ficar vazio.")
    return value


class PolicyCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=5000)
    category: PolicyCategory = PolicyCategory.OTHER
    priority: int = Field(default=100, ge=0, le=1000)

    @field_validator("title", "content")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _required_text(value)


class PolicyUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1, max_length=5000)
    category: PolicyCategory | None = None
    priority: int | None = Field(default=None, ge=0, le=1000)
    status: KnowledgeStatus | None = None

    @field_validator("title", "content")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("O texto não pode ser nulo.")
        return _required_text(value)

    @field_validator("category", "priority", "status")
    @classmethod
    def reject_null(
        cls, value: int | PolicyCategory | KnowledgeStatus | None
    ) -> int | PolicyCategory | KnowledgeStatus:
        if value is None:
            raise ValueError("O valor não pode ser nulo.")
        return value

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        return self


class PolicyOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    title: str
    content: str
    category: PolicyCategory
    priority: int
    status: KnowledgeStatus
    created_at: datetime
    updated_at: datetime


class FAQCreate(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=5000)

    @field_validator("question", "answer")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _required_text(value)


class FAQUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=1, max_length=2000)
    answer: str | None = Field(default=None, min_length=1, max_length=5000)
    status: KnowledgeStatus | None = None

    @field_validator("question", "answer")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("O texto não pode ser nulo.")
        return _required_text(value)

    @field_validator("status")
    @classmethod
    def reject_null(cls, value: KnowledgeStatus | None) -> KnowledgeStatus | None:
        if value is None:
            raise ValueError("O status não pode ser nulo.")
        return value

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        return self


class FAQOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    question: str
    answer: str
    status: KnowledgeStatus
    created_at: datetime
    updated_at: datetime


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _currency(value: str) -> str:
    value = value.strip().upper()
    if len(value) != 3 or not value.isalpha():
        raise ValueError("A moeda deve usar um código de três letras, como BRL.")
    return value


class CatalogCreateBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=255)
    price_mode: PriceMode
    price_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    currency: str = Field(default="BRL", min_length=3, max_length=3)
    availability: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("description", "category", "notes")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        return _optional_text(value)

    @field_validator("currency")
    @classmethod
    def clean_currency(cls, value: str) -> str:
        return _currency(value)

    @model_validator(mode="after")
    def validate_price(self) -> Self:
        if self.price_mode == PriceMode.ON_REQUEST and self.price_amount is not None:
            raise ValueError("Preço sob consulta não deve possuir valor.")
        if self.price_mode != PriceMode.ON_REQUEST and self.price_amount is None:
            raise ValueError("Preço fixo ou inicial exige um valor.")
        return self


class ProductCreate(CatalogCreateBase):
    sku: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=50)

    @field_validator("sku", "unit")
    @classmethod
    def clean_product_text(cls, value: str | None) -> str | None:
        return _optional_text(value)


class ServiceCreate(CatalogCreateBase):
    duration_minutes: int | None = Field(default=None, gt=0, le=525600)
    requires_scheduling: bool = False


class CatalogUpdateBase(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, max_length=255)
    price_mode: PriceMode | None = None
    price_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    availability: AvailabilityStatus | None = None
    notes: str | None = Field(default=None, max_length=5000)
    status: KnowledgeStatus | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("O nome não pode ser nulo.")
        return _clean_name(value)

    @field_validator("description", "category", "notes")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        return _optional_text(value)

    @field_validator("currency")
    @classmethod
    def clean_currency(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("A moeda não pode ser nula.")
        return _currency(value)

    @field_validator("price_mode", "availability", "status")
    @classmethod
    def reject_required_null(cls, value):
        if value is None:
            raise ValueError("O valor não pode ser nulo.")
        return value

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos uma alteração.")
        return self


class ProductUpdate(CatalogUpdateBase):
    sku: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=50)

    @field_validator("sku", "unit")
    @classmethod
    def clean_product_text(cls, value: str | None) -> str | None:
        return _optional_text(value)


class ServiceUpdate(CatalogUpdateBase):
    duration_minutes: int | None = Field(default=None, gt=0, le=525600)
    requires_scheduling: bool | None = None

    @field_validator("requires_scheduling")
    @classmethod
    def reject_scheduling_null(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("A exigência de agendamento não pode ser nula.")
        return value


class CatalogOutBase(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    name: str
    description: str | None
    category: str | None
    price_mode: PriceMode
    price_amount: Decimal | None
    currency: str
    availability: AvailabilityStatus
    notes: str | None
    status: KnowledgeStatus
    created_at: datetime
    updated_at: datetime


class ProductOut(CatalogOutBase):
    sku: str | None
    unit: str | None


class ServiceOut(CatalogOutBase):
    duration_minutes: int | None
    requires_scheduling: bool


class KnowledgeOnboardingRunCreate(BaseModel):
    template_code: str = Field(default="default_business_v2", min_length=1, max_length=100)
    template_version: int = Field(default=2, ge=1)
    answers: dict[str, Any] = Field(default_factory=dict)


class KnowledgeOnboardingRunUpdate(BaseModel):
    answers: dict[str, Any]

    @model_validator(mode="after")
    def validate_non_empty(self) -> Self:
        if not self.answers:
            raise ValueError("Informe ao menos uma resposta.")
        return self


class KnowledgeOnboardingPreviewPolicy(BaseModel):
    source_code: str
    title: str
    content: str
    category: PolicyCategory


class KnowledgeOnboardingPreviewFAQ(BaseModel):
    source_code: str
    question: str
    answer: str


class KnowledgeOnboardingPreviewCatalogItem(BaseModel):
    source_code: str
    kind: Literal["product", "service"]
    name: str
    description: str | None = None
    category: str | None = None
    price_mode: PriceMode = PriceMode.ON_REQUEST
    price_amount: Decimal | None = None
    currency: str = "BRL"
    availability: AvailabilityStatus = AvailabilityStatus.AVAILABLE
    notes: str | None = None
    sku: str | None = None
    unit: str | None = None
    duration_minutes: int | None = None
    requires_scheduling: bool = False


class KnowledgeOnboardingPreviewOut(BaseModel):
    template_code: str
    template_version: int
    completion_score: int
    company_profile: dict[str, Any] = Field(default_factory=dict)
    policies: list[KnowledgeOnboardingPreviewPolicy] = Field(default_factory=list)
    faqs: list[KnowledgeOnboardingPreviewFAQ]
    products: list[KnowledgeOnboardingPreviewCatalogItem]
    services: list[KnowledgeOnboardingPreviewCatalogItem]
    agent_behavior: dict[str, Any] = Field(default_factory=dict)
    skipped: list[str] = Field(default_factory=list)


class KnowledgeOnboardingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    knowledge_base_id: uuid.UUID | None
    published_base_id: uuid.UUID | None
    template_code: str
    template_version: int
    status: KnowledgeOnboardingRunStatus
    answers: dict[str, Any]
    generated_preview: dict[str, Any] | None
    completion_score: int
    published_at: datetime | None
    agent_behavior_applied_at: datetime | None = None
    # Derivado: publicado com respostas de comportamento ainda não aplicadas.
    agent_behavior_pending: bool = False
    created_at: datetime
    updated_at: datetime


class KnowledgeOnboardingPublishOut(BaseModel):
    run: KnowledgeOnboardingRunOut
    created: int
    updated: int
    skipped: int
    target_ids: list[uuid.UUID]
    # Respostas de comportamento ficam no run; quem aplica é o formulário do Agent.
    agent_behavior_pending: bool = False


class KnowledgeStructuredIndexOut(BaseModel):
    indexed: int
    deleted: int
    skipped: int = 0


class KnowledgeStructuredIndexQueuedOut(BaseModel):
    status: Literal["queued"] = "queued"


class KnowledgeOnboardingQuestionOptionOut(BaseModel):
    value: str
    label: str


class KnowledgeOnboardingTargetOut(BaseModel):
    type: str
    field: str | None = None
    kind: str | None = None
    category: str | None = None


class KnowledgeOnboardingQuestionDefinitionOut(BaseModel):
    code: str
    label: str
    help_text: str | None
    type: str
    required: bool
    max_length: int | None
    max_items: int | None
    placeholder: str | None
    options: list[KnowledgeOnboardingQuestionOptionOut]
    destinations: list[str]
    target: KnowledgeOnboardingTargetOut | None = None


class KnowledgeOnboardingSectionDefinitionOut(BaseModel):
    code: str
    title: str
    description: str | None
    scope: str = "company"
    questions: list[KnowledgeOnboardingQuestionDefinitionOut]


class KnowledgeOnboardingTemplateDefinitionOut(BaseModel):
    code: str
    version: int
    title: str
    description: str | None
    sections: list[KnowledgeOnboardingSectionDefinitionOut]
