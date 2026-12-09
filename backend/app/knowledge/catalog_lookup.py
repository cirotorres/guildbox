"""Consulta estruturada do catálogo do Agent (spec 0006).

Preço, duração e disponibilidade saem sempre da tabela, nunca de texto
embedado. A relevância textual usa `pg_trgm`; o embedding só complementa.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from sqlalchemy import Float, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.agents.models import Agent
from app.companies.models import Company
from app.core.config import get_settings
from app.knowledge.models import (
    AvailabilityStatus,
    CatalogItem,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    ProductDetails,
    ServiceDetails,
    StructuredKnowledgeEmbedding,
    StructuredSourceKind,
    agent_knowledge_bases,
)

_MIN_TEXT_SCORE = 0.2
_MIN_EMBEDDING_SCORE = 0.5
_EMBEDDING_MIN_CHARACTERS = 3


@dataclass(frozen=True)
class CatalogLookupQuery:
    text: str | None
    kind: Literal["product", "service"] | None = None
    category: str | None = None
    max_price: Decimal | None = None
    min_price: Decimal | None = None
    sort: Literal["relevance", "price_asc", "price_desc"] = "relevance"
    limit: int | None = 5  # None = sem limite (uso interno); o endpoint impõe 1..20
    only_available: bool = False


@dataclass(frozen=True)
class CatalogLookupItem:
    knowledge_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    kind: str
    name: str
    description: str | None
    category: str | None
    price_mode: str
    price_amount: Decimal | None
    currency: str
    availability: str
    notes: str | None
    duration_minutes: int | None
    requires_scheduling: bool | None
    sku: str | None
    unit: str | None
    score: float


def lookup(
    db: Session, company: Company, agent: Agent, query: CatalogLookupQuery
) -> list[CatalogLookupItem]:
    """Itens ativos das Bases ativas associadas ao Agent, filtrados e ordenados."""
    if agent.company_id != company.id:
        return []
    text_value = (query.text or "").strip()
    columns = [Knowledge, CatalogItem, ServiceDetails, ProductDetails]
    if text_value:
        name_similarity = func.similarity(func.coalesce(Knowledge.name, ""), text_value)
        category_similarity = func.similarity(
            func.coalesce(CatalogItem.category, ""), text_value
        )
        description_similarity = func.similarity(
            func.coalesce(CatalogItem.description, ""), text_value
        )
        text_score = func.greatest(
            name_similarity, category_similarity * 0.8, description_similarity * 0.6
        )
        ilike = case(
            (Knowledge.name.ilike(f"%{_escape_like(text_value)}%", escape="\\"), 1.0),
            else_=0.0,
        )
        columns += [cast(text_score, Float), cast(ilike, Float)]
    else:
        columns += [literal(0.0), literal(0.0)]

    stmt = (
        select(*columns)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(KnowledgeBase, KnowledgeBase.id == Knowledge.knowledge_base_id)
        .join(
            agent_knowledge_bases,
            (agent_knowledge_bases.c.knowledge_base_id == KnowledgeBase.id)
            & (agent_knowledge_bases.c.company_id == company.id),
        )
        .outerjoin(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .outerjoin(ProductDetails, ProductDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company.id,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            Knowledge.kind.in_((KnowledgeKind.PRODUCT, KnowledgeKind.SERVICE)),
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
            agent_knowledge_bases.c.agent_id == agent.id,
        )
    )
    if query.kind:
        stmt = stmt.where(Knowledge.kind == query.kind)
    if query.category:
        stmt = stmt.where(
            CatalogItem.category.ilike(f"%{_escape_like(query.category.strip())}%", escape="\\")
        )
    if query.only_available:
        stmt = stmt.where(CatalogItem.availability == AvailabilityStatus.AVAILABLE)
    price_sort = query.sort in ("price_asc", "price_desc")
    if price_sort:
        stmt = stmt.where(CatalogItem.price_amount.is_not(None))
    if query.max_price is not None:
        stmt = stmt.where(
            (CatalogItem.price_amount <= query.max_price) | CatalogItem.price_amount.is_(None)
        )
    if query.min_price is not None:
        stmt = stmt.where(
            (CatalogItem.price_amount >= query.min_price) | CatalogItem.price_amount.is_(None)
        )
    rows = db.execute(stmt).all()

    embedding_scores = (
        _embedding_scores(db, company, [row[0].id for row in rows], text_value)
        if len(text_value) >= _EMBEDDING_MIN_CHARACTERS and rows
        else {}
    )
    items: list[CatalogLookupItem] = []
    for knowledge, item, service, product, text_score, ilike in rows:
        emb = embedding_scores.get(knowledge.id, 0.0)
        if text_value and not (
            text_score >= _MIN_TEXT_SCORE or ilike == 1.0 or emb >= _MIN_EMBEDDING_SCORE
        ):
            continue
        items.append(
            CatalogLookupItem(
                knowledge_id=knowledge.id,
                knowledge_base_id=knowledge.knowledge_base_id,
                kind=str(knowledge.kind),
                name=knowledge.name or "",
                description=item.description,
                category=item.category,
                price_mode=str(item.price_mode),
                price_amount=item.price_amount,
                currency=item.currency,
                availability=str(item.availability),
                notes=item.notes,
                duration_minutes=service.duration_minutes if service else None,
                requires_scheduling=service.requires_scheduling if service else None,
                sku=product.sku if product else None,
                unit=product.unit if product else None,
                score=min(1.0, 0.6 * text_score + 0.2 * ilike + 0.2 * emb),
            )
        )
    items.sort(key=_sort_key(query))
    return items if query.limit is None else items[: query.limit]


def _sort_key(query: CatalogLookupQuery):
    if query.sort == "price_asc":
        return lambda item: (item.price_amount, -item.score, item.name.casefold())
    if query.sort == "price_desc":
        return lambda item: (-item.price_amount, -item.score, item.name.casefold())
    filtered_by_price = query.max_price is not None or query.min_price is not None
    # Em relevância, itens sob consulta vão ao final quando há filtro de preço.
    return lambda item: (
        filtered_by_price and item.price_amount is None,
        -item.score,
        item.name.casefold(),
    )


def _embedding_scores(
    db: Session, company: Company, knowledge_ids: list[uuid.UUID], text_value: str
) -> dict[uuid.UUID, float]:
    from app.knowledge.structured_indexing import get_embedding_provider

    try:
        vector = get_embedding_provider().embed(text_value)[0]
    except Exception:
        return {}
    settings = get_settings()
    distance = StructuredKnowledgeEmbedding.embedding.cosine_distance(vector)
    try:
        rows = db.execute(
            select(StructuredKnowledgeEmbedding.knowledge_id, func.min(distance))
            .where(
                StructuredKnowledgeEmbedding.company_id == company.id,
                # Mesmo espaço vetorial da consulta (spec 0010).
                StructuredKnowledgeEmbedding.embedding_model == settings.embedding_space,
                StructuredKnowledgeEmbedding.embedding_dimensions
                == settings.embedding_dimensions,
                StructuredKnowledgeEmbedding.knowledge_id.in_(knowledge_ids),
                StructuredKnowledgeEmbedding.kind.in_(
                    (StructuredSourceKind.PRODUCT, StructuredSourceKind.SERVICE)
                ),
            )
            .group_by(StructuredKnowledgeEmbedding.knowledge_id)
        ).all()
    except Exception:
        # Vetor de dimensão inválida: a consulta textual continua valendo.
        db.rollback()
        return {}
    return {
        knowledge_id: max(0.0, min(1.0, 1.0 - float(row_distance)))
        for knowledge_id, row_distance in rows
    }


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def catalog_terms(db: Session, company: Company, agent: Agent) -> list[str]:
    """Nomes e categorias do catálogo do Agent (dica de vocabulário do planner)."""
    items = lookup(db, company, agent, CatalogLookupQuery(text=None, limit=None))
    terms = {item.name for item in items} | {item.category for item in items if item.category}
    return sorted(terms)
