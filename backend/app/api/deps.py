"""Dependências transversais da API.

Aqui fica a resolução do usuário autenticado e da empresa (tenant).

O isolamento Multi-Tenant começa neste ponto: a empresa é sempre derivada do
token (via user.company_id), NUNCA de um parâmetro enviado pelo cliente.
"""

import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.companies import repository
from app.companies.models import Company, User, UserRole
from app.core.database import get_db
from app.core.email import EmailSender, get_email_sender
from app.core.exceptions import PermissionDeniedError
from app.core.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

DbSession = Annotated[Session, Depends(get_db)]
Token = Annotated[str, Depends(oauth2_scheme)]
EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]


class NotAuthenticatedError(PermissionDeniedError):
    """Token ausente, inválido ou usuário inexistente."""

    status_code = 401


def get_current_user(db: DbSession, token: Token) -> User:
    """Resolve o usuário autenticado a partir do JWT."""
    payload = decode_access_token(token)
    if payload is None:
        raise NotAuthenticatedError("Token inválido ou expirado.")

    subject = payload.get("sub")
    if subject is None:
        raise NotAuthenticatedError("Token inválido.")

    try:
        user_id = uuid.UUID(subject)
    except ValueError as exc:
        raise NotAuthenticatedError("Token inválido.") from exc

    user = repository.get_user_by_id(db, user_id)
    if user is None:
        raise NotAuthenticatedError("Usuário não encontrado.")
    if payload.get("ver") != user.auth_version:
        raise NotAuthenticatedError("Sessão inválida ou revogada.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_company(db: DbSession, user: CurrentUser) -> Company:
    """Resolve a empresa (tenant) do usuário autenticado.

    Toda rota que opera sobre dados da empresa deve depender disto — assim o
    tenant vem sempre do token, garantindo o isolamento entre empresas.
    """
    company = repository.get_company_by_id(db, user.company_id)
    if company is None:
        raise NotAuthenticatedError("Empresa não encontrada.")
    return company


CurrentCompany = Annotated[Company, Depends(get_current_company)]


def require_owner(user: CurrentUser) -> User:
    """Exige que o usuário autenticado seja o Owner da empresa.

    Ações que alteram o estado da empresa — conectar/remover canais, editar
    agentes, mudar plano — são exclusivas do proprietário (BR-005). O Operator
    tem acesso apenas de leitura/operação limitada (BR-006). Rotas de mutação
    dependem disto; rotas de leitura usam apenas get_current_user.
    """
    if user.role != UserRole.OWNER:
        raise PermissionDeniedError("Apenas o proprietário pode realizar esta ação.")
    return user


CurrentOwner = Annotated[User, Depends(require_owner)]


def require_operator(user: CurrentUser) -> User:
    """Exige Operator para ações que representam uma proposta, não publicação."""
    if user.role != UserRole.OPERATOR:
        raise PermissionDeniedError("Apenas operadores podem solicitar alterações.")
    return user


CurrentOperator = Annotated[User, Depends(require_operator)]
