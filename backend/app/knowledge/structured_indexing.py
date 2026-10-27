"""Indexação semântica de Knowledge estruturado.

Esse índice é separado de `DocumentChunk` porque Políticas, FAQ, Produtos e
Serviços já nascem normalizados em tabelas próprias. A ideia é permitir RAG
também sobre esses itens, sem transformar tudo em arquivo/documento.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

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
    db: Session, company: Company, knowledge_base_id: uuid.UUID
) -> tuple[KnowledgeBase, list[StructuredKnowledgeDraft]]:
    base = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        ).with_for_update()
    )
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
    db: Session, company: Company, knowledge_base_id: uuid.UUID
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
    db.add(base)
    db.commit()


def index_structured_knowledge_base(
    db: Session, company: Company, knowledge_base_id: uuid.UUID
) -> StructuredKnowledgeIndexResult:
    """Recria os embeddings de uma Base estruturada.

    A recriação completa é intencional no MVP: deixa o comando idempotente,
    simples de auditar e evita inconsistência quando políticas/FAQ/catálogo mudam.
    """

    base, drafts = _drafts_for_base(db, company, knowledge_base_id)
    settings = get_settings()
    provider = get_embedding_provider()
    batch_size = settings.embedding_batch_size
    now = datetime.now(UTC)

    deleted = db.execute(
        delete(StructuredKnowledgeEmbedding).where(
            StructuredKnowledgeEmbedding.company_id == company.id,
            StructuredKnowledgeEmbedding.knowledge_base_id == knowledge_base_id,
        )
    ).rowcount or 0

    for start in range(0, len(drafts), batch_size):
        batch = drafts[start : start + batch_size]
        try:
            vectors = provider.embed([item.content for item in batch])
        except Exception as exc:
            db.rollback()
            _mark_index_failed(db, company, knowledge_base_id)
            raise StructuredKnowledgeIndexUnavailableError(
                "Não foi possível gerar embeddings para a base estruturada."
            ) from exc
        for draft, vector in zip(batch, vectors, strict=True):
            if len(vector) != settings.embedding_dimensions:
                db.rollback()
                _mark_index_failed(db, company, knowledge_base_id)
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

    base.structured_index_status = StructuredKnowledgeIndexStatus.READY
    base.structured_index_version = base.content_version
    base.structured_indexed_at = now
    db.add(base)
    db.commit()
    return StructuredKnowledgeIndexResult(indexed=len(drafts), deleted=deleted)
