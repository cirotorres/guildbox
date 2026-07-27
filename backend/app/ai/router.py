"""Endpoints do AI Engine: Playground e busca vetorial técnica."""

import uuid

from fastapi import APIRouter

from app.ai import engine, retrieval
from app.ai.schemas import (
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    PlaygroundRequest,
    PlaygroundResponse,
)
from app.api.deps import CurrentCompany, CurrentUser, DbSession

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
