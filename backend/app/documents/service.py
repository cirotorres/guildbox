"""Validação, armazenamento e ciclo de vida dos Documents."""

import csv
import hashlib
import io
import uuid
import zipfile
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.companies.models import Company, User
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError
from app.documents import repository
from app.documents.models import Document, DocumentIndexStatus, DocumentStatus
from app.documents.schemas import DocumentPreviewOut
from app.documents.storage import DocumentStorage, DocumentStorageError, LocalDocumentStorage
from app.knowledge import repository as knowledge_repository
from app.knowledge.models import KnowledgeBase, KnowledgeBaseStatus


class InvalidDocumentError(DomainError):
    status_code = 400


class DocumentConflictError(DomainError):
    status_code = 409


class DocumentStorageUnavailableError(DomainError):
    status_code = 503


class DocumentProcessingUnavailableError(DomainError):
    status_code = 503


ALLOWED_CONTENT_TYPES = {
    ".csv": {
        "text/csv",
        "application/csv",
        "text/plain",
        "application/vnd.ms-excel",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    },
}


@lru_cache
def get_document_storage() -> DocumentStorage:
    settings = get_settings()
    if settings.document_storage_backend != "local":
        raise RuntimeError(
            f"Backend de documentos ainda não implementado: {settings.document_storage_backend}"
        )
    return LocalDocumentStorage(settings.document_local_storage_path)


def _get_owned_base(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> KnowledgeBase:
    knowledge_base = knowledge_repository.get_for_company(
        db, company.id, knowledge_base_id, for_update=for_update
    )
    if knowledge_base is None:
        raise NotFoundError("Base de Conhecimento não encontrada.")
    return knowledge_base


def _clean_filename(filename: str | None) -> tuple[str, str]:
    if not filename:
        raise InvalidDocumentError("O arquivo precisa possuir um nome.")
    original_filename = Path(filename.replace("\\", "/")).name.strip()
    if not original_filename or len(original_filename) > 255 or "\x00" in original_filename:
        raise InvalidDocumentError("Nome de arquivo inválido.")
    extension = Path(original_filename).suffix.lower()
    if extension not in ALLOWED_CONTENT_TYPES:
        raise InvalidDocumentError("Formato inválido. Envie um arquivo CSV ou XLSX.")
    return original_filename, extension


def _read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    upload.file.seek(0)
    content = upload.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise InvalidDocumentError(
            f"O arquivo excede o limite técnico de {max_bytes // (1024 * 1024)} MB."
        )
    if not content:
        raise InvalidDocumentError("O arquivo não pode estar vazio.")
    return content


def _validate_content_type(extension: str, content_type: str | None) -> str:
    normalized = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if normalized not in ALLOWED_CONTENT_TYPES[extension]:
        raise InvalidDocumentError("O tipo de conteúdo não corresponde ao formato do arquivo.")
    return normalized


def _validate_csv(content: bytes, max_rows: int) -> None:
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidDocumentError("O CSV deve estar codificado em UTF-8.") from exc
    if "\x00" in decoded:
        raise InvalidDocumentError("O CSV contém bytes nulos inválidos.")
    sample = decoded[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
    except csv.Error as exc:
        raise InvalidDocumentError("O CSV deve usar vírgula ou ponto e vírgula.") from exc
    row_count = sum(1 for _ in csv.reader(io.StringIO(decoded), dialect))
    if row_count == 0:
        raise InvalidDocumentError("O CSV não possui linhas válidas.")
    if row_count > max_rows:
        raise InvalidDocumentError(f"O CSV excede o limite de {max_rows} linhas.")


def _validate_xlsx(
    content: bytes,
    *,
    max_rows: int,
    max_sheets: int,
    max_uncompressed_bytes: int,
) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as workbook:
            names = set(workbook.namelist())
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise InvalidDocumentError("O XLSX não possui uma estrutura válida.")
            if len(names) > 10_000:
                raise InvalidDocumentError("O XLSX possui arquivos internos em excesso.")
            total_uncompressed = sum(item.file_size for item in workbook.infolist())
            if total_uncompressed > max_uncompressed_bytes:
                raise InvalidDocumentError("O conteúdo descompactado do XLSX excede o limite.")
            sheets = sorted(
                name
                for name in names
                if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
            )
            if not sheets:
                raise InvalidDocumentError("O XLSX não possui planilhas.")
            if len(sheets) > max_sheets:
                raise InvalidDocumentError(
                    f"O XLSX excede o limite de {max_sheets} planilhas."
                )
            row_count = sum(workbook.read(sheet).count(b"<row") for sheet in sheets)
            if row_count > max_rows:
                raise InvalidDocumentError(
                    f"O XLSX excede o limite de {max_rows} linhas."
                )
    except (zipfile.BadZipFile, OSError) as exc:
        raise InvalidDocumentError("O XLSX está corrompido ou é inválido.") from exc


def create(
    db: Session,
    company: Company,
    user: User,
    knowledge_base_id: uuid.UUID,
    upload: UploadFile,
) -> Document:
    settings = get_settings()
    knowledge_base = _get_owned_base(
        db, company, knowledge_base_id, for_update=True
    )
    if knowledge_base.status != KnowledgeBaseStatus.ACTIVE:
        raise DocumentConflictError(
            "Restaure a Base de Conhecimento antes de enviar documentos."
        )

    original_filename, extension = _clean_filename(upload.filename)
    content_type = _validate_content_type(extension, upload.content_type)
    content = _read_limited(
        upload, settings.document_max_file_size_mb * 1024 * 1024
    )
    if extension == ".csv":
        _validate_csv(content, settings.document_max_rows)
    else:
        _validate_xlsx(
            content,
            max_rows=settings.document_max_rows,
            max_sheets=settings.document_max_xlsx_sheets,
            max_uncompressed_bytes=(
                settings.document_xlsx_max_uncompressed_mb * 1024 * 1024
            ),
        )

    document_id = uuid.uuid4()
    storage_key = f"{company.id}/{document_id}{extension}"
    storage = get_document_storage()
    try:
        storage.put(storage_key, content)
    except DocumentStorageError as exc:
        raise DocumentStorageUnavailableError(
            "Não foi possível armazenar o documento."
        ) from exc

    document = Document(
        id=document_id,
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        uploaded_by_user_id=user.id,
        original_filename=original_filename,
        file_extension=extension.removeprefix("."),
        content_type=content_type,
        size_bytes=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        storage_backend=storage.backend_name,
        storage_key=storage_key,
        status=DocumentStatus.UPLOADED,
    )
    knowledge_base.content_version += 1
    db.add(document)
    db.add(knowledge_base)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete(storage_key)
        except DocumentStorageError:
            pass
        raise
    db.refresh(document)
    return document


def list_documents(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[Document]:
    _get_owned_base(db, company, knowledge_base_id)
    return repository.list_by_base(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )


def get(db: Session, company: Company, document_id: uuid.UUID) -> Document:
    document = repository.get_for_company(db, company.id, document_id)
    if document is None:
        raise NotFoundError("Documento não encontrado.")
    return document


def archive(db: Session, company: Company, document_id: uuid.UUID) -> Document:
    document = repository.get_for_company(
        db, company.id, document_id, for_update=True
    )
    if document is None:
        raise NotFoundError("Documento não encontrado.")
    if document.status == DocumentStatus.ARCHIVED:
        return document

    knowledge_base = _get_owned_base(
        db, company, document.knowledge_base_id, for_update=True
    )
    document.status = DocumentStatus.ARCHIVED
    document.archived_at = datetime.now(UTC)
    if document.index_status in {
        DocumentIndexStatus.QUEUED,
        DocumentIndexStatus.INDEXING,
    }:
        document.index_status = DocumentIndexStatus.FAILED
        document.index_error_message = "Indexação interrompida pelo arquivamento."
    knowledge_base.content_version += 1
    db.add(document)
    db.add(knowledge_base)
    db.commit()
    db.refresh(document)
    return document


def queue_processing(
    db: Session, company: Company, document_id: uuid.UUID
) -> Document:
    document = repository.get_for_company(
        db, company.id, document_id, for_update=True
    )
    if document is None:
        raise NotFoundError("Documento não encontrado.")
    if document.status == DocumentStatus.ARCHIVED:
        raise DocumentConflictError("Restaure o documento antes de processá-lo.")
    if document.status in {DocumentStatus.QUEUED, DocumentStatus.PROCESSING}:
        raise DocumentConflictError("O documento já está aguardando ou em processamento.")
    if document.index_status in {
        DocumentIndexStatus.QUEUED,
        DocumentIndexStatus.INDEXING,
    }:
        raise DocumentConflictError(
            "Aguarde a indexação terminar antes de reprocessar o documento."
        )
    knowledge_base = _get_owned_base(
        db, company, document.knowledge_base_id, for_update=True
    )
    if knowledge_base.status != KnowledgeBaseStatus.ACTIVE:
        raise DocumentConflictError(
            "Restaure a Base de Conhecimento antes de processar documentos."
        )
    document.status = DocumentStatus.QUEUED
    document.error_message = None
    document.queued_at = datetime.now(UTC)
    document.processing_started_at = None
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def dispatch_processing(document_id: uuid.UUID) -> None:
    """Enfileira sem importar Dramatiq durante o carregamento do módulo web."""
    from app.workers.tasks import process_document

    process_document.send(str(document_id))


def mark_dispatch_failed(
    db: Session, company: Company, document_id: uuid.UUID
) -> None:
    document = repository.get_for_company(
        db, company.id, document_id, for_update=True
    )
    if document is not None and document.status == DocumentStatus.QUEUED:
        document.status = DocumentStatus.FAILED
        document.error_message = "Não foi possível enfileirar o processamento."
        document.processed_at = datetime.now(UTC)
        db.add(document)
        db.commit()


def preview(
    db: Session, company: Company, document_id: uuid.UUID
) -> DocumentPreviewOut:
    document = get(db, company, document_id)
    if document.status != DocumentStatus.READY:
        raise DocumentConflictError(
            "A pré-visualização estará disponível quando o documento estiver pronto."
        )
    result = repository.get_processing_result(db, document.id)
    if result is None:
        raise DocumentConflictError("O resultado do processamento não está disponível.")
    return DocumentPreviewOut(
        document_id=document.id,
        status=document.status,
        row_count=result.row_count,
        column_count=result.column_count,
        sheet_count=result.sheet_count,
        schema_summary=result.schema_summary,
        rows=result.preview,
        parser_version=result.parser_version,
        processed_at=result.processed_at,
    )


def queue_indexing(db: Session, company: Company, document_id: uuid.UUID) -> Document:
    document = repository.get_for_company(
        db, company.id, document_id, for_update=True
    )
    if document is None:
        raise NotFoundError("Documento não encontrado.")
    if document.status != DocumentStatus.READY:
        raise DocumentConflictError("Processe o documento antes de indexá-lo.")
    if document.index_status in {
        DocumentIndexStatus.QUEUED,
        DocumentIndexStatus.INDEXING,
    }:
        raise DocumentConflictError("O documento já está aguardando ou sendo indexado.")
    document.index_status = DocumentIndexStatus.QUEUED
    document.index_error_message = None
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def dispatch_indexing(document_id: uuid.UUID) -> None:
    from app.workers.tasks import index_document

    index_document.send(str(document_id))


def mark_index_dispatch_failed(
    db: Session, company: Company, document_id: uuid.UUID
) -> None:
    document = repository.get_for_company(
        db, company.id, document_id, for_update=True
    )
    if document is not None and document.index_status == DocumentIndexStatus.QUEUED:
        document.index_status = (
            DocumentIndexStatus.READY if document.indexed_at is not None
            else DocumentIndexStatus.FAILED
        )
        document.index_error_message = "Não foi possível enfileirar a indexação."
        db.add(document)
        db.commit()
