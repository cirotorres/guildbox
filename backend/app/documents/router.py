"""Endpoints de upload e metadados dos Documents."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, UploadFile, status

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.documents import service
from app.documents.schemas import DocumentOut, DocumentPreviewOut

router = APIRouter()


@router.post(
    "/bases/{knowledge_base_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    knowledge_base_id: uuid.UUID,
    file: Annotated[UploadFile, File(...)],
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> DocumentOut:
    document = service.create(db, company, owner, knowledge_base_id, file)
    return DocumentOut.model_validate(document)


@router.get(
    "/bases/{knowledge_base_id}/documents", response_model=list[DocumentOut]
)
def list_documents(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[DocumentOut]:
    documents = service.list_documents(
        db,
        company,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [DocumentOut.model_validate(item) for item in documents]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> DocumentOut:
    return DocumentOut.model_validate(service.get(db, company, document_id))


@router.patch("/documents/{document_id}/archive", response_model=DocumentOut)
def archive_document(
    document_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> DocumentOut:
    return DocumentOut.model_validate(service.archive(db, company, document_id))


@router.get("/documents/{document_id}/preview", response_model=DocumentPreviewOut)
def preview_document(
    document_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> DocumentPreviewOut:
    return service.preview(db, company, document_id)


@router.post(
    "/documents/{document_id}/reprocess",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_document(
    document_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> DocumentOut:
    document = service.queue_processing(db, company, document_id)
    try:
        service.dispatch_processing(document.id)
    except Exception as exc:
        service.mark_dispatch_failed(db, company, document.id)
        raise service.DocumentProcessingUnavailableError(
            "Não foi possível enfileirar o processamento."
        ) from exc
    return DocumentOut.model_validate(document)


@router.post(
    "/documents/{document_id}/index",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def index_document(
    document_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> DocumentOut:
    document = service.queue_indexing(db, company, document_id)
    try:
        service.dispatch_indexing(document.id)
    except Exception as exc:
        service.mark_index_dispatch_failed(db, company, document.id)
        raise service.DocumentProcessingUnavailableError(
            "Não foi possível enfileirar a indexação."
        ) from exc
    return DocumentOut.model_validate(document)
