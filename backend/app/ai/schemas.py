"""Contratos públicos do retrieval técnico e do Playground."""

import uuid
from enum import StrEnum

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
