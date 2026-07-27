"""Contratos públicos dos documentos; detalhes de storage não são expostos."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.documents.models import DocumentIndexStatus, DocumentStatus


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    uploaded_by_user_id: uuid.UUID | None
    original_filename: str
    file_extension: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    status: DocumentStatus
    error_message: str | None
    archived_at: datetime | None
    processing_attempts: int
    queued_at: datetime | None
    processing_started_at: datetime | None
    processed_at: datetime | None
    index_status: DocumentIndexStatus
    index_attempts: int
    index_error_message: str | None
    indexed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentPreviewOut(BaseModel):
    document_id: uuid.UUID
    status: DocumentStatus
    row_count: int
    column_count: int
    sheet_count: int
    schema_summary: dict
    rows: list[dict]
    parser_version: int
    processed_at: datetime
