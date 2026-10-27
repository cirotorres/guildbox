"""Gestão da empresa e da equipe (Owner/Operator).

Dono das entidades Company, User e Invitation. Estas rotas são para quem já
está autenticado gerenciar a própria empresa:

  - leitura (ver empresa) — qualquer usuário autenticado;
  - mutações (editar empresa, convidar/remover, revogar) — apenas o Owner
    (BR-005/006), via CurrentOwner.

O aceite de convite NÃO fica aqui: ele acontece antes do login (o convidado
ainda não tem conta), então vive em auth/. Isolamento Multi-Tenant: a empresa
vem sempre do token (CurrentCompany).
"""

import uuid

from fastapi import APIRouter, status

from app.api.deps import (
    CurrentCompany,
    CurrentOwner,
    CurrentUser,
    DbSession,
    EmailSenderDep,
)
from app.companies import profile as company_profile
from app.companies import service
from app.companies.models import CompanyProfile
from app.companies.readiness import compute_readiness
from app.companies.schemas import (
    CompanyOut,
    CompanyProfileOut,
    CompanyProfileUpdate,
    CompanyUpdate,
    InvitationCreate,
    InvitationOut,
    ReadinessOut,
    UserOut,
)

router = APIRouter()


@router.get("/me", response_model=CompanyOut)
def get_my_company(company: CurrentCompany, _user: CurrentUser) -> CompanyOut:
    """Dados da empresa do usuário autenticado."""
    return CompanyOut.model_validate(company)


@router.patch("/me", response_model=CompanyOut)
def update_my_company(
    data: CompanyUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> CompanyOut:
    """Edita a empresa (Owner). No MVP, apenas o nome."""
    updated = service.update_company(db, company, data)
    return CompanyOut.model_validate(updated)


@router.get("/me/readiness", response_model=ReadinessOut)
def get_my_company_readiness(
    db: DbSession, company: CurrentCompany, _user: CurrentUser
) -> ReadinessOut:
    """Checklist de prontidão da operação (qualquer usuário da Company)."""
    return ReadinessOut.model_validate(compute_readiness(db, company))


@router.get("/me/profile", response_model=CompanyProfileOut)
def get_my_company_profile(
    db: DbSession, company: CurrentCompany, _user: CurrentUser
) -> CompanyProfileOut:
    """Perfil da Empresa (cria vazio na primeira leitura) com completude."""
    return _profile_out(company_profile.get_or_create_profile(db, company))


@router.put("/me/profile", response_model=CompanyProfileOut)
def replace_my_company_profile(
    data: CompanyProfileUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> CompanyProfileOut:
    """Substitui o Perfil da Empresa (Owner); repetir o mesmo conteúdo é no-op."""
    return _profile_out(company_profile.update_profile(db, company, data))


def _profile_out(profile: CompanyProfile) -> CompanyProfileOut:
    values = {
        field: getattr(profile, field)
        for field in CompanyProfileOut.model_fields
        if field != "completion"
    }
    values["completion"] = company_profile.profile_completion(profile)
    return CompanyProfileOut.model_validate(values)


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> list[UserOut]:
    """Lista os usuários da empresa (Owner)."""
    users = service.list_users(db, company)
    return [UserOut.model_validate(u) for u in users]


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_user(
    user_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    owner: CurrentOwner,
) -> None:
    """Remove um Operator da empresa (Owner). Não remove o próprio dono."""
    service.remove_operator(db, company, owner, user_id)


@router.post(
    "/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED
)
def create_invitation(
    data: InvitationCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
    email_sender: EmailSenderDep,
) -> InvitationOut:
    """Convida um colaborador por e-mail (Owner)."""
    invitation = service.create_invitation(db, company, data.email, email_sender)
    return InvitationOut.model_validate(invitation)


@router.get("/invitations", response_model=list[InvitationOut])
def list_invitations(
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> list[InvitationOut]:
    """Lista os convites pendentes da empresa (Owner)."""
    invitations = service.list_pending_invitations(db, company)
    return [InvitationOut.model_validate(i) for i in invitations]


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(
    invitation_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> None:
    """Revoga um convite pendente (Owner)."""
    service.revoke_invitation(db, company, invitation_id)
