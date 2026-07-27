"""Consultas persistentes de Documents sempre filtradas pelo tenant."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.documents.models import (
    Document,
    DocumentChunk,
    DocumentProcessingResult,
    DocumentStatus,
)


def list_by_base(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[Document]:
    stmt = select(Document).where(
        Document.company_id == company_id,
        Document.knowledge_base_id == knowledge_base_id,
    )
    if not include_archived:
        stmt = stmt.where(Document.status != DocumentStatus.ARCHIVED)
    return list(db.scalars(stmt.order_by(Document.created_at.desc(), Document.id)))


def get_for_company(
    db: Session,
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Document | None:
    stmt = select(Document).where(
        Document.id == document_id,
        Document.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_by_id(
    db: Session, document_id: uuid.UUID, *, for_update: bool = False
) -> Document | None:
    stmt = select(Document).where(Document.id == document_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_processing_result(
    db: Session, document_id: uuid.UUID, *, for_update: bool = False
) -> DocumentProcessingResult | None:
    stmt = select(DocumentProcessingResult).where(
        DocumentProcessingResult.document_id == document_id
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def delete_chunks(db: Session, document_id: uuid.UUID) -> None:
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
