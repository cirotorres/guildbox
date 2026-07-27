"""Fluxo de autenticação.

Este é o único módulo que lida com credenciais: aplica hash na senha, delega
a persistência ao módulo companies e emite/valida o JWT. A regra de domínio
(criar empresa + owner) vive em companies; aqui cuidamos apenas do "acesso".
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.auth import repository as auth_repository
from app.auth.models import PasswordResetToken
from app.companies import repository
from app.companies import service as companies_service
from app.companies.models import Company, User
from app.companies.schemas import AcceptInvitationRequest, SignupRequest
from app.core.config import get_settings
from app.core.email import EmailSender
from app.core.exceptions import DomainError
from app.core.security import (
    create_access_token,
    generate_password_reset_token,
    hash_password,
    hash_password_reset_token,
    verify_password,
)

logger = logging.getLogger("guildbox.auth")

_RESET_REQUEST_RESPONSE = (
    "Se o e-mail estiver cadastrado, enviaremos as instruções de recuperação."
)
_RESET_SUCCESS_RESPONSE = "Senha redefinida com sucesso. Faça login novamente."


class InvalidCredentialsError(DomainError):
    """Email ou senha inválidos."""

    status_code = 401


class InvalidPasswordResetTokenError(DomainError):
    """Token inexistente, expirado ou já utilizado — mesma resposta para todos."""

    status_code = 400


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
    token = issue_token(owner)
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
    token = issue_token(user)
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
    return create_access_token(
        subject=str(user.id), extra_claims={"ver": user.auth_version}
    )


def request_password_reset(
    db: Session, email: str, sender: EmailSender
) -> str:
    """Cria e envia um token sem revelar se o e-mail pertence a um usuário."""
    user = repository.get_user_by_email(db, email, for_update=True)
    if user is None:
        return _RESET_REQUEST_RESPONSE

    settings = get_settings()
    now = datetime.now(UTC)
    raw_token = generate_password_reset_token()
    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_password_reset_token(raw_token),
        expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
    )
    auth_repository.invalidate_active_reset_tokens(db, user.id, now)
    db.add(reset_token)
    db.commit()

    link = f"{settings.frontend_url}/redefinir-senha?token={raw_token}"
    try:
        sender.send(
            to=user.email,
            subject="Redefinição de senha do GuildBox",
            html=(
                "<p>Recebemos uma solicitação para redefinir sua senha.</p>"
                f'<p><a href="{link}">Clique aqui para criar uma nova senha</a>.</p>'
                f"<p>Este link expira em {settings.password_reset_expire_minutes} minutos. "
                "Se você não fez esta solicitação, ignore este e-mail.</p>"
            ),
        )
    except Exception:  # O endpoint público não pode revelar falhas por existência da conta.
        logger.exception("Falha ao enviar e-mail de recuperação de senha")
        auth_repository.invalidate_active_reset_tokens(db, user.id, datetime.now(UTC))
        db.commit()

    return _RESET_REQUEST_RESPONSE


def reset_password(db: Session, raw_token: str, new_password: str) -> str:
    """Consome atomicamente o token, troca a senha e revoga sessões anteriores."""
    now = datetime.now(UTC)
    reset_token = auth_repository.get_reset_token_for_update(
        db, hash_password_reset_token(raw_token)
    )
    if (
        reset_token is None
        or reset_token.used_at is not None
        or reset_token.expires_at <= now
    ):
        raise InvalidPasswordResetTokenError("Token inválido ou expirado.")

    user = repository.get_user_by_id(db, reset_token.user_id)
    if user is None:
        raise InvalidPasswordResetTokenError("Token inválido ou expirado.")

    user.password_hash = hash_password(new_password)
    user.auth_version += 1
    auth_repository.invalidate_active_reset_tokens(db, user.id, now)
    db.add(user)
    db.commit()
    return _RESET_SUCCESS_RESPONSE
