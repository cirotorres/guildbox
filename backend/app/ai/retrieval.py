"""Conhecimento estruturado e busca vetorial, isolados por Agent e tenant."""

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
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
    rules: list[PlaygroundSource]
    evidence: list[PlaygroundSource]


_STOP_WORDS = {
    "a", "aonde", "ao", "aos", "as", "atendem", "com", "como", "da", "das",
    "de", "do", "dos", "e", "em", "essa", "esse", "esta", "este", "eu",
    "deixar", "mais", "me", "na", "nas", "no", "nos", "o", "onde", "os",
    "para", "por", "qual", "que", "queria", "quero", "respeito", "saber",
    "tem", "um", "uma", "vcs", "voce", "voces", "vou",
}

_INSTITUTIONAL_QUERY_TERMS = {
    "empresa",
    "negocio",
    "barbearia",
    "loja",
    "sobre",
    "somos",
    "voces",
}
_INSTITUTIONAL_QUESTION_TERMS = {
    "quem",
    "oferece",
    "oferecem",
    "faz",
    "fazem",
    "trabalha",
    "trabalham",
    "servicos",
    "sobre",
    "empresa",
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


def _looks_institutional_query(query: str, query_tokens: set[str]) -> bool:
    folded = normalize("NFKD", query.casefold()).encode("ascii", "ignore").decode()
    if any(
        phrase in folded
        for phrase in (
            "quem sao voces",
            "quem e a empresa",
            "quem e essa empresa",
            "fale sobre",
            "me fale sobre",
            "sobre a empresa",
            "a respeito da empresa",
            "o que voces fazem",
            "com o que voces trabalham",
            "trabalham com o que",
        )
    ):
        return True
    return bool(query_tokens & _INSTITUTIONAL_QUERY_TERMS)


def looks_like_price_query(query: str) -> bool:
    """Indica pergunta comercial sobre preço sem decidir a resposta final."""
    return bool(_tokens(query) & _PRICE_QUERY_TERMS)


def looks_like_scheduling_info_query(query: str) -> bool:
    """Indica pergunta informativa sobre agenda/ordem de chegada."""
    return bool(_tokens(query) & _SCHEDULING_INFO_QUERY_TERMS)


def _institutional_boost(query: str, query_tokens: set[str], question: str) -> float:
    if not _looks_institutional_query(query, query_tokens):
        return 0.0
    question_tokens = _tokens(question)
    if question_tokens & _INSTITUTIONAL_QUESTION_TERMS:
        return 0.45
    return 0.0


def _scheduling_faq_boost(query_tokens: set[str], question: str) -> float:
    if not query_tokens & _SCHEDULING_INFO_QUERY_TERMS:
        return 0.0
    question_tokens = _tokens(question)
    if question_tokens & _SCHEDULING_INFO_QUERY_TERMS:
        return 0.28
    return 0.0


def _institutional_scheduling_penalty(query_tokens: set[str], question: str) -> float:
    if not query_tokens & _SCHEDULING_INFO_QUERY_TERMS:
        return 0.0
    question_tokens = _tokens(question)
    if question_tokens & _INSTITUTIONAL_QUESTION_TERMS:
        return 0.22
    return 0.0


def _price_catalog_boost(query_tokens: set[str], item: CatalogItem) -> float:
    if not query_tokens & _PRICE_QUERY_TERMS:
        return 0.0
    if item.price_amount is not None:
        return 0.12
    if str(item.price_mode) == "on_request":
        return 0.04
    return 0.0


def _institutional_price_penalty(query_tokens: set[str], question: str) -> float:
    if not query_tokens & _PRICE_QUERY_TERMS:
        return 0.0
    question_tokens = _tokens(question)
    if question_tokens & _INSTITUTIONAL_QUESTION_TERMS:
        return 0.18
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


def _search_structured_embeddings(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    query: str,
    *,
    limit: int,
) -> list[PlaygroundSource]:
    settings = get_settings()
    try:
        query_embedding = get_embedding_provider().embed(query)[0]
    except Exception:
        return []
    if len(query_embedding) != settings.embedding_dimensions:
        return []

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
        # Até a 0005, políticas chegam ao prompt pelo bloco `rules`; repeti-las
        # como evidência duplicaria o conteúdo.
        if source_kind is None or source_kind == PlaygroundSourceKind.POLICY:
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


def search_structured_knowledge(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    query: str,
    *,
    limit: int,
) -> StructuredKnowledge:
    """Carrega políticas sempre e ranqueia FAQ/catálogo por semântica + lexical."""
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")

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

    # Transição até a 0005: políticas ativas preenchem o bloco `rules`
    # ("REGRAS CONFIÁVEIS DA EMPRESA") e não entram em `evidence`.
    policy_rows = db.execute(
        select(KnowledgeBase, Knowledge, CustomerPolicy)
        .join(agent_knowledge_bases, base_join)
        .join(Knowledge, Knowledge.knowledge_base_id == KnowledgeBase.id)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(*common, Knowledge.kind == KnowledgeKind.POLICY)
        .order_by(CustomerPolicy.priority, CustomerPolicy.title)
    ).all()
    rules = [
        PlaygroundSource(
            kind=PlaygroundSourceKind.POLICY,
            source_id=knowledge.id,
            knowledge_base_id=base.id,
            knowledge_base_name=base.name,
            title=policy.title,
            excerpt=policy.content,
        )
        for base, knowledge, policy in policy_rows
    ]

    semantic_candidates = _search_structured_embeddings(
        db,
        company,
        agent.id,
        query,
        limit=max(limit, get_settings().ai_structured_max_items),
    )
    candidates: list[PlaygroundSource] = []
    query_tokens = _tokens(query)
    faq_rows = db.execute(
        select(KnowledgeBase, Knowledge, FrequentlyAskedQuestion)
        .join(agent_knowledge_bases, base_join)
        .join(Knowledge, Knowledge.knowledge_base_id == KnowledgeBase.id)
        .join(FrequentlyAskedQuestion, FrequentlyAskedQuestion.knowledge_id == Knowledge.id)
        .where(*common, Knowledge.kind == KnowledgeKind.FAQ)
    ).all()
    for base, knowledge, faq in faq_rows:
        score = _relevance(query_tokens, faq.question, faq.answer)
        score = min(
            1.0,
            score + _institutional_boost(query, query_tokens, faq.question),
        )
        score = max(0.0, score - _institutional_price_penalty(query_tokens, faq.question))
        score = min(1.0, score + _scheduling_faq_boost(query_tokens, faq.question))
        score = max(
            0.0,
            score - _institutional_scheduling_penalty(query_tokens, faq.question),
        )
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

    live_profile = _live_profile_sources(db, company, agent, query, query_tokens)
    semantic_candidates = [
        _with_live_profile_text(source, live_profile)
        for source in semantic_candidates
        if source.kind != PlaygroundSourceKind.COMPANY_PROFILE or source.source_id in live_profile
    ]
    candidates.extend(source for source in live_profile.values() if source.score)
    candidates = _merge_structured_sources(semantic_candidates, candidates)
    candidates.sort(
        key=lambda item: (
            -(item.score or 0),
            item.kind not in {PlaygroundSourceKind.SERVICE, PlaygroundSourceKind.PRODUCT},
            item.title.casefold(),
        )
    )
    return StructuredKnowledge(rules=rules, evidence=candidates[:limit])


# Mesma pergunta da antiga FAQ sintética de identidade, para o mesmo reforço.
_PROFILE_IDENTITY_TOPIC = "Quem é a empresa e o que ela oferece?"


def _live_profile_sources(
    db: Session, company: Company, agent, query: str, query_tokens: set[str]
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
        if key == "identidade":
            boost = _institutional_boost(query, query_tokens, _PROFILE_IDENTITY_TOPIC)
            score = min(1.0, score + boost)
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

    associated_base = db.scalar(
        select(agent_knowledge_bases.c.knowledge_base_id)
        .where(
            agent_knowledge_bases.c.company_id == company.id,
            agent_knowledge_bases.c.agent_id == agent.id,
        )
        .limit(1)
    )
    if associated_base is None:
        return []

    settings = get_settings()
    try:
        query_embedding = get_embedding_provider().embed(query)[0]
    except Exception as exc:
        raise RetrievalUnavailableError(
            "Não foi possível gerar o embedding da consulta."
        ) from exc
    if len(query_embedding) != settings.embedding_dimensions:
        raise RetrievalUnavailableError("O embedding da consulta possui dimensão inválida.")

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
