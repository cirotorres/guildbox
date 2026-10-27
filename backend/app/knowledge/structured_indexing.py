"""Indexação semântica de Knowledge estruturado.

Esse índice é separado de `DocumentChunk` porque Políticas, FAQ, Produtos e
Serviços já nascem normalizados em tabelas próprias. A ideia é permitir RAG
também sobre esses itens, sem transformar tudo em arquivo/documento.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, delete, inspect, or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.ai.provider import EmbeddingProvider, build_embedding_provider
from app.companies.models import Company, CompanyProfile
from app.companies.profile import render_profile_sections
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError
from app.knowledge.models import (
    CatalogItem,
    CustomerPolicy,
    FrequentlyAskedQuestion,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    ProductDetails,
    ServiceDetails,
    StructuredKnowledgeEmbedding,
    StructuredKnowledgeIndexStatus,
    StructuredSourceKind,
)

logger = logging.getLogger(__name__)

# `db.info[...]`: Bases que pediram reindexação nesta sessão (uma por id).
REINDEX_INFO_KEY = "reindex_base_ids"
_INDEX_ERROR_MAX_CHARACTERS = 1000


class StructuredKnowledgeIndexUnavailableError(DomainError):
    status_code = 503


@dataclass(frozen=True)
class StructuredKnowledgeDraft:
    knowledge_id: uuid.UUID | None
    knowledge_base_id: uuid.UUID
    kind: StructuredSourceKind
    title: str
    content: str


@dataclass(frozen=True)
class StructuredKnowledgeIndexResult:
    indexed: int
    deleted: int
    skipped: int = 0


def get_embedding_provider() -> EmbeddingProvider:
    return build_embedding_provider()


def _price(mode: str, amount: Decimal | None, currency: str) -> str:
    if mode == "on_request" or amount is None:
        return "sob consulta"
    prefix = "a partir de " if mode == "starting_at" else ""
    return f"{prefix}{currency} {amount:.2f}"


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _drafts_for_base(
    db: Session, company: Company, knowledge_base_id: uuid.UUID, *, lock: bool = True
) -> tuple[KnowledgeBase, list[StructuredKnowledgeDraft]]:
    stmt = select(KnowledgeBase).where(
        KnowledgeBase.id == knowledge_base_id,
        KnowledgeBase.company_id == company.id,
        KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
    )
    # O job lê sem lock: segurar a Base durante o embedding travaria edições.
    base = db.scalar(stmt.with_for_update() if lock else stmt)
    if base is None:
        raise NotFoundError("Base de Conhecimento não encontrada ou arquivada.")

    drafts: list[StructuredKnowledgeDraft] = []
    if base.is_primary:
        # O Perfil é da Company e é indexado só na Base principal (D3).
        drafts.extend(_profile_drafts(db.get(CompanyProfile, company.id), base))

    policy_rows = db.execute(
        select(Knowledge, CustomerPolicy)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company.id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            Knowledge.kind == KnowledgeKind.POLICY,
        )
        .order_by(CustomerPolicy.priority, CustomerPolicy.title)
    ).all()
    for knowledge, policy in policy_rows:
        drafts.append(
            StructuredKnowledgeDraft(
                knowledge_id=knowledge.id,
                knowledge_base_id=base.id,
                kind=StructuredSourceKind.POLICY,
                title=policy.title,
                content="\n".join(
                    [
                        "Tipo: política",
                        f"Título: {policy.title}",
                        f"Conteúdo: {policy.content}",
                    ]
                ),
            )
        )

    faq_rows = db.execute(
        select(Knowledge, FrequentlyAskedQuestion)
        .join(FrequentlyAskedQuestion, FrequentlyAskedQuestion.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company.id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            Knowledge.kind == KnowledgeKind.FAQ,
        )
        .order_by(FrequentlyAskedQuestion.question)
    ).all()
    for knowledge, faq in faq_rows:
        drafts.append(
            StructuredKnowledgeDraft(
                knowledge_id=knowledge.id,
                knowledge_base_id=base.id,
                kind=StructuredSourceKind.FAQ,
                title=faq.question,
                content="\n".join(
                    [
                        "Tipo: pergunta frequente",
                        f"Pergunta: {faq.question}",
                        f"Resposta: {faq.answer}",
                    ]
                ),
            )
        )

    for kind, source_kind, details_model, extra_fields in (
        (
            KnowledgeKind.PRODUCT,
            StructuredSourceKind.PRODUCT,
            ProductDetails,
            lambda details: [
                f"SKU: {details.sku or 'não informado'}",
                f"Unidade: {details.unit or 'não informada'}",
            ],
        ),
        (
            KnowledgeKind.SERVICE,
            StructuredSourceKind.SERVICE,
            ServiceDetails,
            lambda details: [
                (
                    "Duração: "
                    f"{details.duration_minutes} minutos"
                    if details.duration_minutes
                    else "Duração: não informada"
                ),
                (
                    "Exige agendamento: sim"
                    if details.requires_scheduling
                    else "Exige agendamento: não"
                ),
            ],
        ),
    ):
        rows = db.execute(
            select(Knowledge, CatalogItem, details_model)
            .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
            .join(details_model, details_model.knowledge_id == Knowledge.id)
            .where(
                Knowledge.company_id == company.id,
                Knowledge.knowledge_base_id == base.id,
                Knowledge.status == KnowledgeStatus.ACTIVE,
                Knowledge.kind == kind,
            )
            .order_by(Knowledge.name)
        ).all()
        for knowledge, catalog, details in rows:
            content_fields = [
                "Tipo: produto" if kind == KnowledgeKind.PRODUCT else "Tipo: serviço",
                f"Nome: {knowledge.name}",
                f"Descrição: {catalog.description or 'não informada'}",
                f"Categoria: {catalog.category or 'não informada'}",
                f"Preço: {_price(str(catalog.price_mode), catalog.price_amount, catalog.currency)}",
                f"Disponibilidade: {catalog.availability}",
                *extra_fields(details),
            ]
            if catalog.notes:
                content_fields.append(f"Observações: {catalog.notes}")
            drafts.append(
                StructuredKnowledgeDraft(
                    knowledge_id=knowledge.id,
                    knowledge_base_id=base.id,
                    kind=source_kind,
                    title=knowledge.name
                    or ("produto" if kind == KnowledgeKind.PRODUCT else "serviço"),
                    content="\n".join(content_fields),
                )
            )

    return base, drafts


def _profile_drafts(
    profile: CompanyProfile | None, base: KnowledgeBase
) -> list[StructuredKnowledgeDraft]:
    if profile is None:
        return []
    return [
        StructuredKnowledgeDraft(
            knowledge_id=None,
            knowledge_base_id=base.id,
            kind=StructuredSourceKind.COMPANY_PROFILE,
            title=title,
            content=text,
        )
        for _key, title, text in render_profile_sections(profile)
    ]


def _mark_index_failed(
    db: Session, company: Company, knowledge_base_id: uuid.UUID, error: str
) -> None:
    base = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.company_id == company.id,
        )
    )
    if base is None:
        return
    base.structured_index_status = StructuredKnowledgeIndexStatus.FAILED
    base.structured_index_error = error[:_INDEX_ERROR_MAX_CHARACTERS]
    base.structured_index_started_at = None
    db.add(base)
    db.commit()


def _rebuild_embeddings(
    db: Session, company: Company, base: KnowledgeBase, drafts: list[StructuredKnowledgeDraft]
) -> tuple[int, datetime]:
    """Apaga e recria os embeddings da Base, sem tocar no status; não comita."""
    settings = get_settings()
    provider = get_embedding_provider()
    batch_size = settings.embedding_batch_size
    now = datetime.now(UTC)
    deleted = db.execute(
        delete(StructuredKnowledgeEmbedding).where(
            StructuredKnowledgeEmbedding.company_id == company.id,
            StructuredKnowledgeEmbedding.knowledge_base_id == base.id,
        )
    ).rowcount or 0
    for start in range(0, len(drafts), batch_size):
        batch = drafts[start : start + batch_size]
        try:
            vectors = provider.embed([item.content for item in batch])
        except Exception as exc:
            raise StructuredKnowledgeIndexUnavailableError(
                f"Não foi possível gerar embeddings para a base estruturada: {exc}"
            ) from exc
        for draft, vector in zip(batch, vectors, strict=True):
            if len(vector) != settings.embedding_dimensions:
                raise StructuredKnowledgeIndexUnavailableError(
                    "O embedding retornado possui dimensão incompatível."
                )
            db.add(
                StructuredKnowledgeEmbedding(
                    company_id=company.id,
                    knowledge_id=draft.knowledge_id,
                    knowledge_base_id=draft.knowledge_base_id,
                    kind=draft.kind,
                    title=draft.title,
                    content=draft.content,
                    content_hash=_content_hash(draft.content),
                    embedding=vector,
                    embedding_model=settings.ollama_embedding_model,
                    embedding_dimensions=settings.embedding_dimensions,
                    indexed_at=now,
                )
            )
    return deleted, now


def index_structured_knowledge_base(
    db: Session, company: Company, knowledge_base_id: uuid.UUID
) -> StructuredKnowledgeIndexResult:
    """Recria os embeddings de uma Base de forma síncrona (modo manual e scripts).

    A recriação completa é intencional no MVP: deixa o comando idempotente,
    simples de auditar e evita inconsistência quando políticas/FAQ/catálogo mudam.
    """
    base, drafts = _drafts_for_base(db, company, knowledge_base_id)
    try:
        deleted, now = _rebuild_embeddings(db, company, base, drafts)
    except StructuredKnowledgeIndexUnavailableError as exc:
        db.rollback()
        _mark_index_failed(db, company, knowledge_base_id, exc.message)
        raise
    base.structured_index_status = StructuredKnowledgeIndexStatus.READY
    base.structured_index_version = base.content_version
    base.structured_indexed_at = now
    base.structured_index_error = None
    base.structured_index_started_at = None
    db.add(base)
    db.commit()
    return StructuredKnowledgeIndexResult(indexed=len(drafts), deleted=deleted)


# --- Reindexação automática (spec 0007 §2) ---------------------------------


def request_reindex(db: Session, knowledge_base: KnowledgeBase) -> None:
    """Marca a Base para reindexar; o envio ao worker acontece uma vez por sessão.

    Com a reindexação automática desligada, mantém o modo manual (`pending`).
    O chamador é quem comita.
    """
    if not get_settings().structured_index_auto_enabled:
        knowledge_base.structured_index_status = StructuredKnowledgeIndexStatus.PENDING
        return
    knowledge_base.structured_index_status = StructuredKnowledgeIndexStatus.QUEUED
    knowledge_base.structured_index_requested_at = datetime.now(UTC)
    db.info.setdefault(REINDEX_INFO_KEY, set()).add(knowledge_base.id)


def bump_index_version(db: Session, knowledge_base: KnowledgeBase) -> None:
    """O conteúdo indexável da Base mudou: nova versão e pedido de reindexação.

    O incremento é feito no banco (`content_version + 1 ... RETURNING`): o
    objeto em memória pode ter sido lido antes de outra mudança, e somar sobre
    ele perderia aquela versão (R1-F2). O UPDATE trava a linha até o commit.
    """
    if knowledge_base.id is None or inspect(knowledge_base).pending:
        db.flush()
    version = db.execute(
        update(KnowledgeBase)
        .where(KnowledgeBase.id == knowledge_base.id)
        .values(content_version=KnowledgeBase.content_version + 1)
        .returning(KnowledgeBase.content_version)
        .execution_options(synchronize_session=False)
    ).scalar_one()
    set_committed_value(knowledge_base, "content_version", version)
    request_reindex(db, knowledge_base)


def dispatch_reindex(knowledge_base_id: uuid.UUID) -> bool:
    """Envia o job; falha do broker não derruba quem chamou (a E4 recupera)."""
    from app.workers.tasks import index_structured_knowledge_base

    try:
        index_structured_knowledge_base.send(str(knowledge_base_id))
    except Exception:
        logger.warning(
            "Falha ao enfileirar reindexação da Base %s; a recuperação reenvia.",
            knowledge_base_id,
            exc_info=True,
        )
        return False
    return True


def enqueue_pending_reindex(db: Session) -> int:
    """Envia um job por Base pedida nesta sessão e limpa o pedido."""
    base_ids = db.info.pop(REINDEX_INFO_KEY, set())
    for base_id in sorted(base_ids, key=str):
        dispatch_reindex(base_id)
    return len(base_ids)


def index_structured_knowledge_base_by_id(knowledge_base_id: uuid.UUID) -> bool:
    """Executa um job de reindexação; devolve True se gerou embeddings.

    Debounce: só trabalha com a Base `queued` e versão ainda não indexada.
    A versão gravada é a lida no início; se o conteúdo avançou durante o
    embedding, a Base volta para `queued` e um novo job é enviado.
    """
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        base = db.scalar(
            select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id).with_for_update()
        )
        if base is None or base.status != KnowledgeBaseStatus.ACTIVE:
            return False
        if base.structured_index_status != StructuredKnowledgeIndexStatus.QUEUED:
            return False
        if base.structured_index_version == base.content_version:
            base.structured_index_status = StructuredKnowledgeIndexStatus.READY
            base.structured_index_error = None
            db.commit()
            return False
        version = base.content_version
        base.structured_index_status = StructuredKnowledgeIndexStatus.INDEXING
        base.structured_index_started_at = datetime.now(UTC)
        db.commit()

        company = db.get(Company, base.company_id)
        try:
            base, drafts = _drafts_for_base(db, company, knowledge_base_id, lock=False)
            _deleted, now = _rebuild_embeddings(db, company, base, drafts)
            db.commit()
        except Exception as exc:
            db.rollback()
            message = exc.message if isinstance(exc, DomainError) else str(exc)
            _mark_index_failed(db, company, knowledge_base_id, message)
            return False

        base = db.scalar(
            select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id).with_for_update()
        )
        base.structured_index_version = version
        base.structured_indexed_at = now
        base.structured_index_error = None
        base.structured_index_started_at = None
        requeue = base.content_version != version
        if requeue:
            base.structured_index_status = StructuredKnowledgeIndexStatus.QUEUED
            base.structured_index_requested_at = datetime.now(UTC)
        else:
            base.structured_index_status = StructuredKnowledgeIndexStatus.READY
        db.commit()
    if requeue:
        dispatch_reindex(knowledge_base_id)
    return True


def reconcile_structured_indexes(
    db: Session,
    *,
    company_id: uuid.UUID | None = None,
    now: datetime | None = None,
    limit: int = 50,
) -> int:
    """Recupera reindexações órfãs (emenda E4); limitada e idempotente.

    - `queued` sem andar além da carência (envio perdido ou falha entre gravar o
      estado e enfileirar) é reenviada;
    - `indexing` parada além do limite (worker interrompido) volta para `queued`.

    Reenviar é seguro: o job descarta Bases fora de `queued` ou já indexadas.
    Com a reindexação automática desligada, órfãos voltam ao modo manual.
    """
    settings = get_settings()
    now = now or datetime.now(UTC)
    grace = now - timedelta(seconds=settings.structured_index_queued_grace_seconds)
    stale = now - timedelta(seconds=settings.structured_index_indexing_stale_seconds)
    stmt = (
        select(KnowledgeBase)
        .where(
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
            or_(
                and_(
                    KnowledgeBase.structured_index_status == StructuredKnowledgeIndexStatus.QUEUED,
                    or_(
                        KnowledgeBase.structured_index_requested_at.is_(None),
                        KnowledgeBase.structured_index_requested_at < grace,
                    ),
                ),
                and_(
                    KnowledgeBase.structured_index_status
                    == StructuredKnowledgeIndexStatus.INDEXING,
                    or_(
                        KnowledgeBase.structured_index_started_at.is_(None),
                        KnowledgeBase.structured_index_started_at < stale,
                    ),
                ),
            ),
        )
        .order_by(KnowledgeBase.structured_index_requested_at.asc().nulls_first())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    if company_id is not None:
        stmt = stmt.where(KnowledgeBase.company_id == company_id)
    bases = list(db.scalars(stmt))
    if not bases:
        db.rollback()
        return 0
    auto = settings.structured_index_auto_enabled
    for base in bases:
        base.structured_index_started_at = None
        if auto:
            base.structured_index_status = StructuredKnowledgeIndexStatus.QUEUED
            base.structured_index_requested_at = now
        else:
            base.structured_index_status = StructuredKnowledgeIndexStatus.PENDING
    ids = [base.id for base in bases]
    db.commit()
    if auto:
        for base_id in ids:
            dispatch_reindex(base_id)
    return len(ids)
