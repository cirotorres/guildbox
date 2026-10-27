"""Gestão do Funcionário Virtual (Agent — BR-016..024).

Owner gerencia a configuração publicada. Qualquer usuário autenticado da
Company pode visualizar, ativar e pausar (BR-005/006). Alterações propostas por
Operator terão fluxo próprio e não são antecipadas por estes endpoints.
"""

import uuid

from fastapi import APIRouter, status

from app.agents import service
from app.agents.models import AgentChangeRequestStatus
from app.agents.schemas import (
    AgentChangeRequestCreate,
    AgentChangeRequestOut,
    AgentChangeRequestReview,
    AgentCreate,
    AgentOut,
    AgentSuggestionsOut,
    AgentUpdate,
)
from app.agents.suggestions import build_suggestions
from app.api.deps import (
    CurrentCompany,
    CurrentOperator,
    CurrentOwner,
    CurrentUser,
    DbSession,
)
from app.companies.models import CompanyProfile
from app.knowledge import service as knowledge_service
from app.knowledge.schemas import AgentKnowledgeBasesUpdate, KnowledgeBaseOut

router = APIRouter()


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def create_agent(
    data: AgentCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> AgentOut:
    return AgentOut.model_validate(service.create_agent(db, company, data))


@router.get("", response_model=list[AgentOut])
def list_agents(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    channel_id: uuid.UUID | None = None,
) -> list[AgentOut]:
    agents = service.list_agents(db, company, channel_id)
    return [AgentOut.model_validate(agent) for agent in agents]


# Declarada antes de `/{agent_id}` para não ser lida como id.
@router.get("/suggestions", response_model=AgentSuggestionsOut)
def get_agent_suggestions(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> AgentSuggestionsOut:
    """Textos sugeridos a partir do Perfil da Empresa, sem modelo de IA."""
    suggestions = build_suggestions(company, db.get(CompanyProfile, company.id))
    return AgentSuggestionsOut.model_validate(suggestions, from_attributes=True)


@router.get("/change-requests", response_model=list[AgentChangeRequestOut])
def list_change_requests(
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
    request_status: AgentChangeRequestStatus | None = None,
    agent_id: uuid.UUID | None = None,
) -> list[AgentChangeRequestOut]:
    requests = service.list_change_requests(
        db, company, user, status=request_status, agent_id=agent_id
    )
    return [AgentChangeRequestOut.model_validate(item) for item in requests]


@router.get(
    "/change-requests/{request_id}", response_model=AgentChangeRequestOut
)
def get_change_request(
    request_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    user: CurrentUser,
) -> AgentChangeRequestOut:
    request = service.get_change_request(db, company, user, request_id)
    return AgentChangeRequestOut.model_validate(request)


@router.post(
    "/{agent_id}/change-requests",
    response_model=AgentChangeRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_change_request(
    agent_id: uuid.UUID,
    data: AgentChangeRequestCreate,
    db: DbSession,
    company: CurrentCompany,
    operator: CurrentOperator,
) -> AgentChangeRequestOut:
    request = service.create_change_request(
        db, company, operator, agent_id, data.changes
    )
    return AgentChangeRequestOut.model_validate(request)


@router.post(
    "/change-requests/{request_id}/approve", response_model=AgentChangeRequestOut
)
def approve_change_request(
    request_id: uuid.UUID,
    data: AgentChangeRequestReview,
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> AgentChangeRequestOut:
    request = service.approve_change_request(db, company, owner, request_id, data)
    return AgentChangeRequestOut.model_validate(request)


@router.post(
    "/change-requests/{request_id}/reject", response_model=AgentChangeRequestOut
)
def reject_change_request(
    request_id: uuid.UUID,
    data: AgentChangeRequestReview,
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> AgentChangeRequestOut:
    request = service.reject_change_request(db, company, owner, request_id, data)
    return AgentChangeRequestOut.model_validate(request)


@router.get("/{agent_id}/knowledge-bases", response_model=list[KnowledgeBaseOut])
def list_agent_knowledge_bases(
    agent_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[KnowledgeBaseOut]:
    bases = knowledge_service.list_for_agent(db, company, agent_id)
    return [KnowledgeBaseOut.model_validate(item) for item in bases]


@router.put("/{agent_id}/knowledge-bases", response_model=list[KnowledgeBaseOut])
def replace_agent_knowledge_bases(
    agent_id: uuid.UUID,
    data: AgentKnowledgeBasesUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> list[KnowledgeBaseOut]:
    bases = knowledge_service.replace_for_agent(
        db, company, agent_id, data.knowledge_base_ids
    )
    return [KnowledgeBaseOut.model_validate(item) for item in bases]


@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(
    agent_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> AgentOut:
    return AgentOut.model_validate(service.get_agent(db, company, agent_id))


@router.patch("/{agent_id}", response_model=AgentOut)
def update_agent(
    agent_id: uuid.UUID,
    data: AgentUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> AgentOut:
    return AgentOut.model_validate(service.update_agent(db, company, agent_id, data))


@router.post("/{agent_id}/activate", response_model=AgentOut)
def activate_agent(
    agent_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> AgentOut:
    return AgentOut.model_validate(service.activate_agent(db, company, agent_id))


@router.post("/{agent_id}/pause", response_model=AgentOut)
def pause_agent(
    agent_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> AgentOut:
    return AgentOut.model_validate(service.pause_agent(db, company, agent_id))


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(
    agent_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> None:
    service.delete_agent(db, company, agent_id)
