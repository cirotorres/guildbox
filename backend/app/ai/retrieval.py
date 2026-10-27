"""Conhecimento estruturado e busca vetorial, isolados por Agent e tenant."""

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
from app.agents.models import Agent
from app.ai.provider import EmbeddingProvider, build_embedding_provider
from app.ai.schemas import (
    KnowledgeSearchResult,
    PlaygroundSource,
    PlaygroundSourceKind,
)
from app.companies.models import Company, CompanyProfile
from app.companies.profile import (
    profile_section_key,
    profile_source_id,
    render_profile_sections,
)
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError
from app.documents.models import (
    Document,
    DocumentChunk,
    DocumentIndexStatus,
    DocumentStatus,
)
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
    StructuredSourceKind,
    agent_knowledge_bases,
)


class RetrievalUnavailableError(DomainError):
    status_code = 503


@dataclass(frozen=True)
class StructuredKnowledge:
    evidence: list[PlaygroundSource]


@dataclass(frozen=True)
class KnowledgeEvidence:
    """Fontes do turno já mescladas e os avisos da busca (ex.: `retrieval_degraded`)."""

    sources: list[PlaygroundSource]
    warnings: list[str]


class _EmbeddingUnavailable(Exception):
    pass


# Desempate em score igual (spec 0005 §3): política > FAQ > catálogo > Perfil > documento.
_KIND_PRIORITY = {
    PlaygroundSourceKind.POLICY: 0,
    PlaygroundSourceKind.FAQ: 1,
    PlaygroundSourceKind.SERVICE: 2,
    PlaygroundSourceKind.PRODUCT: 2,
    PlaygroundSourceKind.COMPANY_PROFILE: 3,
    PlaygroundSourceKind.DOCUMENT: 4,
}


_STOP_WORDS = {
    "a", "aonde", "ao", "aos", "as", "atendem", "com", "como", "da", "das",
    "de", "do", "dos", "e", "em", "essa", "esse", "esta", "este", "eu",
    "deixar", "mais", "me", "na", "nas", "no", "nos", "o", "onde", "os",
    "para", "por", "qual", "que", "queria", "quero", "respeito", "saber",
    "tem", "um", "uma", "vcs", "voce", "voces", "vou",
}

_PRICE_QUERY_TERMS = {
    "custa",
    "custam",
    "custo",
    "preco",
    "precos",
    "quanto",
    "tabela",
    "valor",
    "valores",
}
_SCHEDULING_INFO_QUERY_TERMS = {
    "agenda",
    "agendamento",
    "agendamentos",
    "agendar",
    "chegada",
    "disponibilidade",
    "encaixe",
    "encaixes",
    "hora",
    "horario",
    "marcada",
    "marcado",
    "ordem",
    "reserva",
    "reservar",
}


def _tokens(value: str) -> set[str]:
    folded = normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
    tokens = {
        token for token in re.findall(r"[a-z0-9]+", folded)
        if len(token) > 1 and token not in _STOP_WORDS
    }
    return _expand_query_tokens(tokens)


def _expand_query_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    if "funcionamento" in tokens:
        expanded.add("atendimento")
    if "abertos" in tokens or "aberto" in tokens:
        expanded.update({"funcionamento", "atendimento"})
    if "carro" in tokens or "estacionamento" in tokens:
        expanded.update({"estacionamento", "vaga", "vagas", "carro"})
    return expanded


def _relevance(query_tokens: set[str], *fields: str | None) -> float:
    candidate = _tokens(" ".join(field or "" for field in fields))
    if not query_tokens or not candidate:
        return 0.0
    overlap = query_tokens & candidate
    if not overlap:
        return 0.0
    return min(1.0, len(overlap) / len(query_tokens) + 0.25)


def looks_like_price_query(query: str) -> bool:
    """Indica pergunta comercial sobre preço sem decidir a resposta final."""
    return bool(_tokens(query) & _PRICE_QUERY_TERMS)


def looks_like_scheduling_info_query(query: str) -> bool:
    """Indica pergunta informativa sobre agenda/ordem de chegada."""
    return bool(_tokens(query) & _SCHEDULING_INFO_QUERY_TERMS)


def _scheduling_faq_boost(query_tokens: set[str], question: str) -> float:
    if not query_tokens & _SCHEDULING_INFO_QUERY_TERMS:
        return 0.0
    question_tokens = _tokens(question)
    if question_tokens & _SCHEDULING_INFO_QUERY_TERMS:
        return 0.28
    return 0.0


def _price_catalog_boost(query_tokens: set[str], item: CatalogItem) -> float:
    if not query_tokens & _PRICE_QUERY_TERMS:
        return 0.0
    if item.price_amount is not None:
        return 0.12
    if str(item.price_mode) == "on_request":
        return 0.04
    return 0.0


def _price(mode: str, amount: Decimal | None, currency: str) -> str:
    if mode == "on_request" or amount is None:
        return "sob consulta"
    prefix = "a partir de " if mode == "starting_at" else ""
    return f"{prefix}{currency} {amount:.2f}"


_STRUCTURED_SOURCE_KINDS: dict[StructuredSourceKind, PlaygroundSourceKind] = {
    StructuredSourceKind.FAQ: PlaygroundSourceKind.FAQ,
    StructuredSourceKind.POLICY: PlaygroundSourceKind.POLICY,
    StructuredSourceKind.PRODUCT: PlaygroundSourceKind.PRODUCT,
    StructuredSourceKind.SERVICE: PlaygroundSourceKind.SERVICE,
    StructuredSourceKind.COMPANY_PROFILE: PlaygroundSourceKind.COMPANY_PROFILE,
}


def _structured_source_kind(kind: StructuredSourceKind | str) -> PlaygroundSourceKind | None:
    """Mapeia o tipo do índice; tipos legados (ex.: `company_rule`) viram None."""
    try:
        return _STRUCTURED_SOURCE_KINDS[StructuredSourceKind(kind)]
    except ValueError:
        return None


def _query_embedding(query: str) -> list[float]:
    """Vetor da consulta; qualquer falha do provedor vira `_EmbeddingUnavailable`."""
    try:
        vector = get_embedding_provider().embed(query)[0]
    except Exception as exc:
        raise _EmbeddingUnavailable from exc
    if len(vector) != get_settings().embedding_dimensions:
        raise _EmbeddingUnavailable
    return vector


def _search_structured_embeddings(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    query_embedding: list[float],
    *,
    limit: int,
) -> list[PlaygroundSource]:
    settings = get_settings()
    distance = StructuredKnowledgeEmbedding.embedding.cosine_distance(
        query_embedding
    ).label("distance")
    base_join = (
        (
            agent_knowledge_bases.c.knowledge_base_id
            == StructuredKnowledgeEmbedding.knowledge_base_id
        )
        & (agent_knowledge_bases.c.company_id == company.id)
    )
    rows = db.execute(
        select(StructuredKnowledgeEmbedding, KnowledgeBase, distance)
        .join(KnowledgeBase, KnowledgeBase.id == StructuredKnowledgeEmbedding.knowledge_base_id)
        .join(agent_knowledge_bases, base_join)
        .where(
            StructuredKnowledgeEmbedding.company_id == company.id,
            StructuredKnowledgeEmbedding.kind != StructuredSourceKind.COMPANY_PROFILE,
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
            agent_knowledge_bases.c.agent_id == agent_id,
        )
        .order_by(distance)
        .limit(limit)
    ).all()
    # O Perfil chega a todo Agent da Company, associado ou não à Base principal.
    profile_rows = db.execute(
        select(StructuredKnowledgeEmbedding, KnowledgeBase, distance)
        .join(KnowledgeBase, KnowledgeBase.id == StructuredKnowledgeEmbedding.knowledge_base_id)
        .where(
            StructuredKnowledgeEmbedding.company_id == company.id,
            StructuredKnowledgeEmbedding.kind == StructuredSourceKind.COMPANY_PROFILE,
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
            KnowledgeBase.is_primary.is_(True),
        )
        .order_by(distance)
        .limit(limit)
    ).all()
    sources: list[PlaygroundSource] = []
    for item, base, row_distance in [*rows, *profile_rows]:
        score = max(-1.0, min(1.0, 1.0 - float(row_distance)))
        if score < settings.ai_retrieval_min_score:
            continue
        source_kind = _structured_source_kind(item.kind)
        if source_kind is None:
            continue
        source_id = item.knowledge_id
        if source_kind == PlaygroundSourceKind.COMPANY_PROFILE:
            section_key = profile_section_key(item.title)
            if section_key is None:
                continue
            source_id = profile_source_id(company.id, section_key)
        sources.append(
            PlaygroundSource(
                kind=source_kind,
                source_id=source_id,
                knowledge_base_id=item.knowledge_base_id,
                knowledge_base_name=base.name,
                title=item.title,
                excerpt=item.content,
                score=score,
            )
        )
    return sources


def _merge_structured_sources(
    semantic: list[PlaygroundSource], lexical: list[PlaygroundSource]
) -> list[PlaygroundSource]:
    by_key: dict[tuple[PlaygroundSourceKind, uuid.UUID], PlaygroundSource] = {}
    for item in [*semantic, *lexical]:
        key = (item.kind, item.source_id)
        current = by_key.get(key)
        if current is None or (item.score or 0.0) > (current.score or 0.0):
            by_key[key] = item
    return list(by_key.values())


def search_knowledge(
    db: Session,
    company: Company,
    agent: Agent,
    query: str,
    *,
    limit: int,
) -> KnowledgeEvidence:
    """Busca única do turno: estruturado (semântico + lexical) e documentos.

    Falha do embedding degrada para a busca lexical com `retrieval_degraded`;
    sem nenhum resultado lexical nessa situação, a busca é indisponível.
    """
    if agent.company_id != company.id:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    settings = get_settings()
    warnings: list[str] = []
    try:
        query_embedding: list[float] | None = _query_embedding(query)
    except _EmbeddingUnavailable:
        query_embedding = None
        warnings.append("retrieval_degraded")

    sources = _structured_candidates(db, company, agent, query, query_embedding)
    if query_embedding is not None:
        sources.extend(
            _document_sources(
                db,
                company,
                agent,
                query_embedding,
                limit=settings.ai_retrieval_top_k,
                min_score=settings.ai_retrieval_min_score,
            )
        )
    elif not sources:
        raise RetrievalUnavailableError("Não foi possível gerar o embedding da consulta.")
    sources.sort(key=_ranking_key)
    return KnowledgeEvidence(sources=sources[:limit], warnings=warnings)


def _ranking_key(item: PlaygroundSource) -> tuple[float, int, str]:
    return (-(item.score or 0), _KIND_PRIORITY[item.kind], item.title.casefold())


def search_structured_knowledge(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    query: str,
    *,
    limit: int,
) -> StructuredKnowledge:
    """Só a parte estruturada, para diagnóstico; o turno usa `search_knowledge`."""
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    try:
        query_embedding: list[float] | None = _query_embedding(query)
    except _EmbeddingUnavailable:
        query_embedding = None
    candidates = _structured_candidates(db, company, agent, query, query_embedding)
    candidates.sort(key=_ranking_key)
    return StructuredKnowledge(evidence=candidates[:limit])


def _structured_candidates(
    db: Session,
    company: Company,
    agent: Agent,
    query: str,
    query_embedding: list[float] | None,
) -> list[PlaygroundSource]:
    """Políticas, FAQ, catálogo e Perfil com score > 0, sem corte."""
    base_join = (
        (agent_knowledge_bases.c.knowledge_base_id == KnowledgeBase.id)
        & (agent_knowledge_bases.c.company_id == company.id)
    )
    common = (
        Knowledge.company_id == company.id,
        Knowledge.status == KnowledgeStatus.ACTIVE,
        KnowledgeBase.company_id == company.id,
        KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        agent_knowledge_bases.c.agent_id == agent.id,
    )
    semantic_candidates = (
        _search_structured_embeddings(
            db,
            company,
            agent.id,
            query_embedding,
            limit=get_settings().ai_structured_max_items,
        )
        if query_embedding is not None
        else []
    )
    candidates: list[PlaygroundSource] = []
    query_tokens = _tokens(query)
    policy_rows = db.execute(
        select(KnowledgeBase, Knowledge, CustomerPolicy)
        .join(agent_knowledge_bases, base_join)
        .join(Knowledge, Knowledge.knowledge_base_id == KnowledgeBase.id)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(*common, Knowledge.kind == KnowledgeKind.POLICY)
    ).all()
    for base, knowledge, policy in policy_rows:
        score = _relevance(query_tokens, policy.title, policy.content)
        if score:
            candidates.append(PlaygroundSource(
                kind=PlaygroundSourceKind.POLICY,
                source_id=knowledge.id,
                knowledge_base_id=base.id,
                knowledge_base_name=base.name,
                title=policy.title,
                excerpt=policy.content,
                score=score,
            ))
    faq_rows = db.execute(
        select(KnowledgeBase, Knowledge, FrequentlyAskedQuestion)
        .join(agent_knowledge_bases, base_join)
        .join(Knowledge, Knowledge.knowledge_base_id == KnowledgeBase.id)
        .join(FrequentlyAskedQuestion, FrequentlyAskedQuestion.knowledge_id == Knowledge.id)
        .where(*common, Knowledge.kind == KnowledgeKind.FAQ)
    ).all()
    for base, knowledge, faq in faq_rows:
        score = _relevance(query_tokens, faq.question, faq.answer)
        score = min(1.0, score + _scheduling_faq_boost(query_tokens, faq.question))
        if score:
            candidates.append(PlaygroundSource(
                kind=PlaygroundSourceKind.FAQ,
                source_id=knowledge.id,
                knowledge_base_id=base.id,
                knowledge_base_name=base.name,
                title=faq.question,
                excerpt=f"Pergunta: {faq.question}\nResposta: {faq.answer}",
                score=score,
            ))

    for kind, details_model, source_kind in (
        (KnowledgeKind.PRODUCT, ProductDetails, PlaygroundSourceKind.PRODUCT),
        (KnowledgeKind.SERVICE, ServiceDetails, PlaygroundSourceKind.SERVICE),
    ):
        catalog_rows = db.execute(
            select(KnowledgeBase, Knowledge, CatalogItem)
            .join(agent_knowledge_bases, base_join)
            .join(Knowledge, Knowledge.knowledge_base_id == KnowledgeBase.id)
            .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
            .join(details_model, details_model.knowledge_id == Knowledge.id)
            .where(*common, Knowledge.kind == kind)
        ).all()
        for base, knowledge, item in catalog_rows:
            score = _relevance(
                query_tokens, knowledge.name, item.description, item.category, item.notes
            )
            score = min(1.0, score + _price_catalog_boost(query_tokens, item))
            if score:
                fields = [
                    f"Nome: {knowledge.name}",
                    f"Descrição: {item.description or 'não informada'}",
                    f"Categoria: {item.category or 'não informada'}",
                    f"Preço: {_price(str(item.price_mode), item.price_amount, item.currency)}",
                    f"Disponibilidade: {item.availability}",
                ]
                if item.notes:
                    fields.append(f"Observações: {item.notes}")
                candidates.append(PlaygroundSource(
                    kind=source_kind,
                    source_id=knowledge.id,
                    knowledge_base_id=base.id,
                    knowledge_base_name=base.name,
                    title=knowledge.name or source_kind.value,
                    excerpt="\n".join(fields),
                    score=score,
                ))

    live_profile = _live_profile_sources(db, company, agent, query_tokens)
    semantic_candidates = [
        _with_live_profile_text(source, live_profile)
        for source in semantic_candidates
        if source.kind != PlaygroundSourceKind.COMPANY_PROFILE or source.source_id in live_profile
    ]
    candidates.extend(source for source in live_profile.values() if source.score)
    return _merge_structured_sources(semantic_candidates, candidates)


def _live_profile_sources(
    db: Session, company: Company, agent: Agent, query_tokens: set[str]
) -> dict[uuid.UUID, PlaygroundSource]:
    """Seções atuais do Perfil, já sem os campos excluídos pelo Agent.

    O texto vem sempre do Perfil vigente, não do índice, para que um Perfil
    alterado e ainda não reindexado nunca devolva um fato antigo.
    """
    profile = db.get(CompanyProfile, company.id)
    primary = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.is_primary.is_(True),
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    )
    if profile is None or primary is None:
        return {}
    sources: dict[uuid.UUID, PlaygroundSource] = {}
    excluded = list(agent.profile_excluded_fields or [])
    for key, title, text in render_profile_sections(profile, excluded):
        score = _relevance(query_tokens, title, text)
        source_id = profile_source_id(company.id, key)
        sources[source_id] = PlaygroundSource(
            kind=PlaygroundSourceKind.COMPANY_PROFILE,
            source_id=source_id,
            knowledge_base_id=primary.id,
            knowledge_base_name=primary.name,
            title=title,
            excerpt=text,
            score=score,
        )
    return sources


def _with_live_profile_text(
    source: PlaygroundSource, live_profile: dict[uuid.UUID, PlaygroundSource]
) -> PlaygroundSource:
    if source.kind != PlaygroundSourceKind.COMPANY_PROFILE:
        return source
    live = live_profile[source.source_id]
    return source.model_copy(update={"excerpt": live.excerpt, "title": live.title})


def get_embedding_provider() -> EmbeddingProvider:
    return build_embedding_provider()


def search_documents(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    query: str,
    *,
    limit: int,
    min_score: float | None = None,
) -> list[KnowledgeSearchResult]:
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    if not _has_associated_base(db, company, agent):
        return []
    try:
        query_embedding = _query_embedding(query)
    except _EmbeddingUnavailable as exc:
        raise RetrievalUnavailableError(
            "Não foi possível gerar o embedding da consulta."
        ) from exc
    return _search_document_chunks(
        db, company, agent, query_embedding, limit=limit, min_score=min_score
    )


def _has_associated_base(db: Session, company: Company, agent: Agent) -> bool:
    return (
        db.scalar(
            select(agent_knowledge_bases.c.knowledge_base_id)
            .where(
                agent_knowledge_bases.c.company_id == company.id,
                agent_knowledge_bases.c.agent_id == agent.id,
            )
            .limit(1)
        )
        is not None
    )


def _document_sources(
    db: Session,
    company: Company,
    agent: Agent,
    query_embedding: list[float],
    *,
    limit: int,
    min_score: float,
) -> list[PlaygroundSource]:
    results = _search_document_chunks(
        db, company, agent, query_embedding, limit=limit, min_score=min_score
    )
    if not results:
        return []
    base_names = {
        base.id: base.name
        for base in db.scalars(
            select(KnowledgeBase).where(
                KnowledgeBase.company_id == company.id,
                KnowledgeBase.id.in_({result.knowledge_base_id for result in results}),
            )
        )
    }
    return [
        document_result_to_source(
            result, base_names.get(result.knowledge_base_id, "Base associada")
        )
        for result in results
    ]


def _search_document_chunks(
    db: Session,
    company: Company,
    agent: Agent,
    query_embedding: list[float],
    *,
    limit: int,
    min_score: float | None,
) -> list[KnowledgeSearchResult]:
    distance = DocumentChunk.embedding.cosine_distance(query_embedding).label(
        "distance"
    )
    stmt = (
        select(DocumentChunk, Document.original_filename, distance)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(
            agent_knowledge_bases,
            (agent_knowledge_bases.c.knowledge_base_id == DocumentChunk.knowledge_base_id)
            & (agent_knowledge_bases.c.company_id == DocumentChunk.company_id),
        )
        .where(
            DocumentChunk.company_id == company.id,
            Document.company_id == company.id,
            Document.status == DocumentStatus.READY,
            Document.index_status == DocumentIndexStatus.READY,
            agent_knowledge_bases.c.agent_id == agent.id,
        )
        .order_by(distance)
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    results = [
        KnowledgeSearchResult(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            knowledge_base_id=chunk.knowledge_base_id,
            original_filename=original_filename,
            sheet_name=chunk.sheet_name,
            source_row_start=chunk.source_row_start,
            source_row_end=chunk.source_row_end,
            content=chunk.content,
            score=max(-1.0, min(1.0, 1.0 - float(row_distance))),
        )
        for chunk, original_filename, row_distance in rows
    ]
    if min_score is not None:
        return [result for result in results if result.score >= min_score]
    return results


def document_result_to_source(
    result: KnowledgeSearchResult, base_name: str
) -> PlaygroundSource:
    return PlaygroundSource(
        kind=PlaygroundSourceKind.DOCUMENT,
        source_id=result.chunk_id,
        knowledge_base_id=result.knowledge_base_id,
        knowledge_base_name=base_name,
        title=result.original_filename,
        excerpt=result.content,
        score=result.score,
        document_id=result.document_id,
        original_filename=result.original_filename,
        sheet_name=result.sheet_name,
        source_row_start=result.source_row_start,
        source_row_end=result.source_row_end,
    )
