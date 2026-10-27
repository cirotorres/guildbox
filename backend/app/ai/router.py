"""Endpoints do AI Engine: Playground e busca vetorial técnica."""

import uuid
from dataclasses import asdict

from fastapi import APIRouter

from app.agents import repository as agent_repository
from app.ai import engine, retrieval
from app.ai.schemas import (
    CatalogLookupItemOut,
    CatalogLookupRequest,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    PlaygroundRequest,
    PlaygroundResponse,
)
from app.api.deps import CurrentCompany, CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.knowledge import catalog_lookup

router = APIRouter()


@router.post(
    "/agents/{agent_id}/playground",
    response_model=PlaygroundResponse,
)
def run_agent_playground(
    agent_id: uuid.UUID,
    data: PlaygroundRequest,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> PlaygroundResponse:
    return engine.run_playground(db, company, agent_id, data.message)


@router.post(
    "/agents/{agent_id}/knowledge-search",
    response_model=list[KnowledgeSearchResult],
)
def search_agent_knowledge(
    agent_id: uuid.UUID,
    data: KnowledgeSearchRequest,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[KnowledgeSearchResult]:
    return retrieval.search_documents(
        db, company, agent_id, data.query, limit=data.limit
    )


@router.post(
    "/agents/{agent_id}/catalog-lookup",
    response_model=list[CatalogLookupItemOut],
)
def lookup_agent_catalog(
    agent_id: uuid.UUID,
    data: CatalogLookupRequest,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[CatalogLookupItemOut]:
    """Consulta técnica do catálogo (Playground técnico e debug); fora da UI de operação."""
    agent = agent_repository.get_for_company(db, company.id, agent_id)
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    items = catalog_lookup.lookup(
        db, company, agent, catalog_lookup.CatalogLookupQuery(**data.model_dump())
    )
    return [CatalogLookupItemOut(**asdict(item)) for item in items]
