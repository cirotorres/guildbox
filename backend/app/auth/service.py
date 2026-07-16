"""Fluxo de autenticação.

Este é o único módulo que lida com credenciais: aplica hash na senha, delega
a persistência ao módulo companies e emite/valida o JWT. A regra de domínio
(criar empresa + owner) vive em companies; aqui cuidamos apenas do "acesso".
"""

from sqlalchemy.orm import Session

from app.companies import repository
from app.companies import service as companies_service
from app.companies.models import Company, User
from app.companies.schemas import AcceptInvitationRequest, SignupRequest
from app.core.exceptions import DomainError
from app.core.security import create_access_token, hash_password, verify_password


class InvalidCredentialsError(DomainError):
    """Email ou senha inválidos."""

    status_code = 401


def signup(db: Session, data: SignupRequest) -> tuple[Company, User, str]:
    """Cria a conta (empresa + owner) e já emite o token de acesso.

    A senha em texto nunca é persistida: aplicamos o hash antes de repassar
    ao service de companies.
    """
    company, owner = companies_service.create_company_with_owner(
        db,
        company_name=data.company_name,
        owner_name=data.owner_name,
        email=data.email,
        password_hash=hash_password(data.password),
    )
    token = create_access_token(subject=str(owner.id))
    return company, owner, token


def accept_invitation(db: Session, data: AcceptInvitationRequest) -> tuple[User, str]:
    """Cria o Operator a partir de um convite e já emite o token (auto-login).

    Mesmo desenho do signup: o hash da senha é feito aqui (fluxo de acesso), a
    criação do usuário fica no service de companies (regra de domínio), e o
    token é emitido no fim para evitar um login extra logo após o cadastro.
    """
    user = companies_service.accept_invitation(
        db,
        token=data.token,
        name=data.name,
        password_hash=hash_password(data.password),
    )
    token = create_access_token(subject=str(user.id))
    return user, token


def authenticate(db: Session, email: str, password: str) -> User:
    """Valida credenciais e retorna o usuário.

    A mesma mensagem de erro é usada para email inexistente e senha errada,
    para não revelar quais emails estão cadastrados.
    """
    user = repository.get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError("Email ou senha inválidos.")
    return user


def issue_token(user: User) -> str:
    return create_access_token(subject=str(user.id))
