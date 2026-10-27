"""Contratos públicos do retrieval técnico e do Playground."""

import uuid
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A consulta não pode ficar vazia.")
        return value


class KnowledgeSearchResult(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    original_filename: str
    sheet_name: str
    source_row_start: int
    source_row_end: int
    content: str
    score: float


class PlaygroundSourceKind(StrEnum):
    POLICY = "policy"
    COMPANY_PROFILE = "company_profile"
    PRODUCT = "product"
    SERVICE = "service"
    FAQ = "faq"
    DOCUMENT = "document"


class PlaygroundRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A mensagem não pode ficar vazia.")
        return value


class PlaygroundSource(BaseModel):
    kind: PlaygroundSourceKind
    source_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    knowledge_base_name: str
    title: str
    excerpt: str
    score: float | None = None
    document_id: uuid.UUID | None = None
    original_filename: str | None = None
    sheet_name: str | None = None
    source_row_start: int | None = None
    source_row_end: int | None = None


class AIEngineResult(BaseModel):
    answer: str
    needs_human: bool
    sources: list[PlaygroundSource]
    warnings: list[str] = Field(default_factory=list)
    # Correlação somente interna; nunca aparece na resposta do Playground.
    usage_record_id: uuid.UUID | None = Field(default=None, exclude=True)


class PlaygroundResponse(AIEngineResult):
    persisted: bool = False
    channel_message_sent: bool = False


class CatalogLookupRequest(BaseModel):
    """Mesmos campos de `CatalogLookupQuery`; `limit` é obrigatório em 1..20."""

    text: str | None = Field(default=None, max_length=300)
    kind: Literal["product", "service"] | None = None
    category: str | None = Field(default=None, max_length=255)
    max_price: Decimal | None = Field(default=None, ge=0)
    min_price: Decimal | None = Field(default=None, ge=0)
    sort: Literal["relevance", "price_asc", "price_desc"] = "relevance"
    limit: int = Field(ge=1, le=20)
    only_available: bool = False


class CatalogLookupItemOut(BaseModel):
    knowledge_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    kind: str
    name: str
    description: str | None
    category: str | None
    price_mode: str
    price_amount: Decimal | None
    currency: str
    availability: str
    notes: str | None
    duration_minutes: int | None
    requires_scheduling: bool | None
    sku: str | None
    unit: str | None
    score: float
