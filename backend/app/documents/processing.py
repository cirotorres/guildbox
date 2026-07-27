"""Execução idempotente do processamento tabular, chamada pelo worker."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.documents import repository, service
from app.documents.models import (
    DocumentIndexStatus,
    DocumentProcessingResult,
    DocumentStatus,
)
from app.documents.parser import DocumentParsingError, parse_document
from app.documents.storage import DocumentStorageError
from app.knowledge import repository as knowledge_repository


def _mark_failed(db: Session, document_id: uuid.UUID, message: str) -> None:
    db.rollback()
    document = repository.get_by_id(db, document_id, for_update=True)
    if document is None or document.status not in {
        DocumentStatus.QUEUED,
        DocumentStatus.PROCESSING,
    }:
        db.rollback()
        return
    document.status = DocumentStatus.FAILED
    document.error_message = message[:2000]
    document.processed_at = datetime.now(UTC)
    db.add(document)
    db.commit()


def process_document_by_id(document_id: uuid.UUID) -> bool:
    """Processa uma tentativa; retorna False para mensagens obsoletas/falhas."""
    settings = get_settings()
    storage = service.get_document_storage()
    normalized_key: str | None = None
    old_normalized_key: str | None = None

    with SessionLocal() as db:
        document = repository.get_by_id(db, document_id, for_update=True)
        if document is None or document.status != DocumentStatus.QUEUED:
            db.rollback()
            return False
        document.status = DocumentStatus.PROCESSING
        document.processing_attempts += 1
        document.processing_started_at = datetime.now(UTC)
        document.processed_at = None
        document.error_message = None
        attempt = document.processing_attempts
        source_key = document.storage_key
        extension = document.file_extension
        company_id = document.company_id
        knowledge_base_id = document.knowledge_base_id
        db.add(document)
        db.commit()

        try:
            content = storage.get(source_key)
            parsed = parse_document(
                content,
                extension,
                preview_limit=settings.document_preview_rows,
                max_rows=settings.document_max_rows,
                max_cell_characters=settings.document_max_cell_characters,
                max_output_bytes=settings.document_max_normalized_size_mb * 1024 * 1024,
            )
            normalized_key = (
                f"{company_id}/{document_id}/normalized-attempt-{attempt}.jsonl"
            )
            storage.put(normalized_key, parsed.normalized_content)

            document = repository.get_by_id(db, document_id, for_update=True)
            if document is None or document.status != DocumentStatus.PROCESSING:
                db.rollback()
                storage.delete(normalized_key)
                return False
            result = repository.get_processing_result(
                db, document_id, for_update=True
            )
            now = datetime.now(UTC)
            if result is None:
                result = DocumentProcessingResult(
                    document_id=document.id,
                    company_id=document.company_id,
                    row_count=parsed.row_count,
                    column_count=parsed.column_count,
                    sheet_count=parsed.sheet_count,
                    schema_summary=parsed.schema_summary,
                    preview=parsed.preview,
                    normalized_storage_key=normalized_key,
                    parser_version=1,
                    processed_at=now,
                )
            else:
                old_normalized_key = result.normalized_storage_key
                result.row_count = parsed.row_count
                result.column_count = parsed.column_count
                result.sheet_count = parsed.sheet_count
                result.schema_summary = parsed.schema_summary
                result.preview = parsed.preview
                result.normalized_storage_key = normalized_key
                result.parser_version = 1
                result.processed_at = now
            knowledge_base = knowledge_repository.get_for_company(
                db, document.company_id, knowledge_base_id, for_update=True
            )
            if knowledge_base is None:
                raise RuntimeError("Base do documento não encontrada.")
            knowledge_base.content_version += 1
            repository.delete_chunks(db, document.id)
            document.status = DocumentStatus.READY
            document.processed_at = now
            document.error_message = None
            document.index_status = DocumentIndexStatus.PENDING
            document.index_error_message = None
            document.indexed_at = None
            document.embedding_model = None
            document.embedding_dimensions = None
            db.add(document)
            db.add(result)
            db.add(knowledge_base)
            db.commit()
        except DocumentParsingError as exc:
            if normalized_key is not None:
                try:
                    storage.delete(normalized_key)
                except DocumentStorageError:
                    pass
            _mark_failed(db, document_id, str(exc))
            return False
        except DocumentStorageError:
            if normalized_key is not None:
                try:
                    storage.delete(normalized_key)
                except DocumentStorageError:
                    pass
            _mark_failed(db, document_id, "Falha ao acessar o armazenamento do documento.")
            return False
        except Exception:
            if normalized_key is not None:
                try:
                    storage.delete(normalized_key)
                except DocumentStorageError:
                    pass
            _mark_failed(db, document_id, "Falha interna ao processar o documento.")
            return False

    if old_normalized_key and old_normalized_key != normalized_key:
        try:
            storage.delete(old_normalized_key)
        except DocumentStorageError:
            pass
    return True
