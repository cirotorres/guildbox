"""Indexação vetorial idempotente dos artefatos JSONL de Documents."""

import hashlib
import uuid
from datetime import UTC, datetime

from app.ai.provider import EmbeddingProvider, build_embedding_provider
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.documents import repository, service
from app.documents.chunking import ChunkingError, build_chunks
from app.documents.models import DocumentChunk, DocumentIndexStatus, DocumentStatus
from app.documents.storage import DocumentStorageError


def get_embedding_provider() -> EmbeddingProvider:
    return build_embedding_provider()


def _fail(document_id: uuid.UUID, message: str) -> None:
    with SessionLocal() as db:
        document = repository.get_by_id(db, document_id, for_update=True)
        if document is None or document.index_status not in {
            DocumentIndexStatus.QUEUED,
            DocumentIndexStatus.INDEXING,
        }:
            db.rollback()
            return
        repository.delete_chunks(db, document_id)
        document.index_status = DocumentIndexStatus.FAILED
        document.index_error_message = message[:2000]
        document.indexed_at = None
        db.add(document)
        db.commit()


def index_document_by_id(document_id: uuid.UUID) -> bool:
    settings = get_settings()

    with SessionLocal() as db:
        document = repository.get_by_id(db, document_id, for_update=True)
        if (
            document is None
            or document.status != DocumentStatus.READY
            or document.index_status != DocumentIndexStatus.QUEUED
        ):
            db.rollback()
            return False
        result = repository.get_processing_result(db, document_id)
        if result is None:
            document.index_status = DocumentIndexStatus.FAILED
            document.index_error_message = "Resultado normalizado não encontrado."
            db.add(document)
            db.commit()
            return False
        document.index_status = DocumentIndexStatus.INDEXING
        document.index_attempts += 1
        document.index_error_message = None
        normalized_key = result.normalized_storage_key
        company_id = document.company_id
        knowledge_base_id = document.knowledge_base_id
        db.add(document)
        db.commit()

    try:
        storage = service.get_document_storage()
        provider = get_embedding_provider()
    except Exception:
        _fail(document_id, "Configuração de indexação indisponível.")
        return False

    try:
        normalized_content = storage.get(normalized_key)
        drafts = build_chunks(
            normalized_content,
            max_characters=settings.document_chunk_max_characters,
            max_rows=settings.document_chunk_max_rows,
            max_chunks=settings.document_max_chunks,
        )
    except ChunkingError as exc:
        _fail(document_id, str(exc))
        return False
    except DocumentStorageError:
        _fail(document_id, "Falha ao ler o conteúdo normalizado.")
        return False

    with SessionLocal() as db:
        repository.delete_chunks(db, document_id)
        db.commit()

    try:
        for batch_start in range(0, len(drafts), settings.embedding_batch_size):
            batch = drafts[batch_start : batch_start + settings.embedding_batch_size]
            embeddings = provider.embed([draft.content for draft in batch])
            if len(embeddings) != len(batch) or any(
                len(vector) != settings.embedding_dimensions for vector in embeddings
            ):
                raise ValueError("O provedor retornou embeddings com dimensão inválida.")
            with SessionLocal() as db:
                document = repository.get_by_id(db, document_id, for_update=True)
                if (
                    document is None
                    or document.status != DocumentStatus.READY
                    or document.index_status != DocumentIndexStatus.INDEXING
                ):
                    repository.delete_chunks(db, document_id)
                    db.commit()
                    return False
                db.add_all(
                    [
                        DocumentChunk(
                            company_id=company_id,
                            document_id=document_id,
                            knowledge_base_id=knowledge_base_id,
                            chunk_index=draft.chunk_index,
                            sheet_name=draft.sheet_name,
                            source_row_start=draft.source_row_start,
                            source_row_end=draft.source_row_end,
                            content=draft.content,
                            content_hash=hashlib.sha256(draft.content.encode()).hexdigest(),
                            embedding=embedding,
                        )
                        for draft, embedding in zip(batch, embeddings, strict=True)
                    ]
                )
                db.commit()
    except Exception:
        _fail(document_id, "Falha ao gerar ou persistir os embeddings.")
        return False

    with SessionLocal() as db:
        document = repository.get_by_id(db, document_id, for_update=True)
        if (
            document is None
            or document.status != DocumentStatus.READY
            or document.index_status != DocumentIndexStatus.INDEXING
        ):
            repository.delete_chunks(db, document_id)
            db.commit()
            return False
        document.index_status = DocumentIndexStatus.READY
        document.index_error_message = None
        document.indexed_at = datetime.now(UTC)
        document.embedding_model = settings.ollama_embedding_model
        document.embedding_dimensions = settings.embedding_dimensions
        db.add(document)
        db.commit()
    return True
