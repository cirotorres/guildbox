"""Autenticação: signup, login e identificação do usuário atual (Fase 1).

Este módulo cuida do FLUXO de autenticação. Os dados de User pertencem ao
módulo companies (todo usuário pertence a uma empresa — BR-001).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession, EmailSenderDep
from app.auth import service
from app.auth.schemas import (
    AcceptInvitationResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
    SignupResponse,
    TokenResponse,
)
from app.companies import service as companies_service
from app.companies.schemas import (
    AcceptInvitationRequest,
    InvitationInfo,
    SignupRequest,
    UserOut,
)

router = APIRouter()


@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
def signup(data: SignupRequest, db: DbSession) -> SignupResponse:
    """Cria a conta (empresa + Owner) e retorna o token de acesso."""
    company, user, token = service.signup(db, data)
    return SignupResponse(company=company, user=user, access_token=token)


@router.post("/login", response_model=TokenResponse)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
) -> TokenResponse:
    """Autentica por email/senha e emite um token.

    Usa o formulário padrão do OAuth2 (campo `username` recebe o email), o
    que integra com o fluxo de autorização do Swagger automaticamente.
    """
    user = service.authenticate(db, email=form.username, password=form.password)
    return TokenResponse(access_token=service.issue_token(user))


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def forgot_password(
    data: ForgotPasswordRequest,
    db: DbSession,
    email_sender: EmailSenderDep,
) -> ForgotPasswordResponse:
    """Solicita o link sem revelar se o e-mail está cadastrado."""
    detail = service.request_password_reset(db, str(data.email), email_sender)
    return ForgotPasswordResponse(detail=detail)


@router.post("/reset-password", response_model=ResetPasswordResponse)
def reset_password(
    data: ResetPasswordRequest,
    db: DbSession,
) -> ResetPasswordResponse:
    detail = service.reset_password(db, data.token, data.new_password)
    return ResetPasswordResponse(detail=detail)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    """Retorna o usuário autenticado (útil para o frontend após o login)."""
    return UserOut.model_validate(user)


@router.get("/invitation", response_model=InvitationInfo)
def invitation_info(token: str, db: DbSession) -> InvitationInfo:
    """Dados públicos de um convite (para o convidado ver antes de se cadastrar).

    Público de propósito: o convidado ainda não tem conta. O token do link é a
    credencial que autoriza a consulta.
    """
    email, company_name = companies_service.get_invitation_info(db, token)
    return InvitationInfo(email=email, company_name=company_name)


@router.post(
    "/accept-invitation",
    response_model=AcceptInvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def accept_invitation(
    data: AcceptInvitationRequest, db: DbSession
) -> AcceptInvitationResponse:
    """Cria o Operator a partir de um convite válido e já retorna o token."""
    user, token = service.accept_invitation(db, data)
    return AcceptInvitationResponse(user=user, access_token=token)
