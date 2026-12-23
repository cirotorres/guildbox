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


def _fail(document_id: uuid.UUID, attempt: int, message: str) -> None:
    with SessionLocal() as db:
        document = repository.get_by_id(db, document_id, for_update=True)
        if (
            document is None
            or document.status != DocumentStatus.READY
            or document.index_status != DocumentIndexStatus.INDEXING
            or document.index_attempts != attempt
        ):
            db.rollback()
            return
        # An existing complete index remains intact; failed refreshes must not
        # destroy it. Retrieval still checks the recorded embedding space.
        if document.indexed_at is not None:
            document.index_status = DocumentIndexStatus.READY
        else:
            repository.delete_chunks(db, document_id)
            document.index_status = DocumentIndexStatus.FAILED
        document.index_error_message = message[:2000]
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
            document.index_status = (
                DocumentIndexStatus.READY if document.indexed_at is not None
                else DocumentIndexStatus.FAILED
            )
            document.index_error_message = "Resultado normalizado não encontrado."
            db.add(document)
            db.commit()
            return False
        document.index_status = DocumentIndexStatus.INDEXING
        document.index_attempts += 1
        attempt = document.index_attempts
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
        _fail(document_id, attempt, "Configuração de indexação indisponível.")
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
        _fail(document_id, attempt, str(exc))
        return False
    except DocumentStorageError:
        _fail(document_id, attempt, "Falha ao ler o conteúdo normalizado.")
        return False

    # Stage the bounded document in memory before replacing the previous index.
    # No provider call holds a database lock; all rows and metadata switch in
    # one transaction. A failed batch never becomes partially searchable.
    chunks: list[DocumentChunk] = []
    try:
        for batch_start in range(0, len(drafts), settings.embedding_batch_size):
            batch = drafts[batch_start : batch_start + settings.embedding_batch_size]
            embeddings = provider.embed([draft.content for draft in batch])
            if len(embeddings) != len(batch) or any(
                len(vector) != settings.embedding_dimensions for vector in embeddings
            ):
                raise ValueError("O provedor retornou embeddings com dimensão inválida.")
            chunks.extend(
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
            )

        with SessionLocal() as db:
            document = repository.get_by_id(db, document_id, for_update=True)
            if (
                document is None
                or document.status != DocumentStatus.READY
                or document.index_status != DocumentIndexStatus.INDEXING
                or document.index_attempts != attempt
            ):
                db.rollback()
                return False
            repository.delete_chunks(db, document_id)
            db.add_all(chunks)
            document.index_status = DocumentIndexStatus.READY
            document.index_error_message = None
            document.indexed_at = datetime.now(UTC)
            document.embedding_model = settings.embedding_space
            document.embedding_dimensions = settings.embedding_dimensions
            db.add(document)
            db.commit()
    except Exception:
        _fail(document_id, attempt, "Falha ao gerar ou persistir os embeddings.")
        return False
    return True
