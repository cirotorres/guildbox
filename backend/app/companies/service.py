"""Regras de negócio de Company e User.

Este service NÃO conhece hashing nem JWT — isso pertence ao módulo auth.
Ele recebe a senha já com hash e cuida apenas da persistência coerente do
domínio (criar empresa + dono na mesma transação, garantir email único).
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.billing.plans import Plan
from app.companies import repository
from app.companies.models import (
    Company,
    Invitation,
    InvitationStatus,
    User,
    UserRole,
)
from app.companies.schemas import CompanyUpdate
from app.core.config import get_settings
from app.core.email import EmailSender
from app.core.exceptions import DomainError, NotFoundError, PermissionDeniedError
from app.core.security import generate_invitation_token


class EmailAlreadyRegisteredError(DomainError):
    """Já existe um usuário com este email (email é único global)."""

    status_code = 409


class InvitationError(DomainError):
    """Convite inexistente, expirado, revogado ou já utilizado."""

    status_code = 400


def create_company_with_owner(
    db: Session,
    *,
    company_name: str,
    owner_name: str,
    email: str,
    password_hash: str,
) -> tuple[Company, User]:
    """Cria uma empresa e seu Owner na mesma transação.

    Uma conta não existe sem empresa (BR-001) e toda empresa precisa de
    exatamente um dono (BR-002). Por isso os dois nascem juntos: se qualquer
    passo falhar, nada é persistido.

    A unicidade do email é checada aqui para retornar um erro claro; o banco
    ainda a garante como última linha de defesa (constraint única).
    """
    if repository.get_user_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError("Email já cadastrado.")

    company = Company(name=company_name, plan=Plan.BASIC)
    owner = User(
        company=company,
        name=owner_name,
        email=email,
        password_hash=password_hash,
        role=UserRole.OWNER,
    )

    db.add(company)
    db.add(owner)
    db.commit()
    db.refresh(company)
    db.refresh(owner)

    return company, owner


# --- Edição da empresa ---------------------------------------------------


def update_company(db: Session, company: Company, data: CompanyUpdate) -> Company:
    """Atualiza os dados editáveis da empresa (no MVP, apenas o nome)."""
    company.name = data.name
    return repository.save_company(db, company)


# --- Gestão de equipe (Operators) ----------------------------------------


def list_users(db: Session, company: Company) -> list[User]:
    return repository.list_users_by_company(db, company.id)


def remove_operator(
    db: Session, company: Company, actor: User, user_id: uuid.UUID
) -> None:
    """Remove um usuário da empresa.

    Salvaguardas de domínio:
      - só remove quem pertence à empresa (senão 404 — isolamento);
      - o Owner nunca pode ser removido (BR-002: a empresa não fica sem dono);
      - ninguém remove a si mesmo (evita o Owner se auto-excluir por engano).
    """
    target = repository.get_user_for_company(db, company.id, user_id)
    if target is None:
        raise NotFoundError("Usuário não encontrado.")
    if target.role == UserRole.OWNER:
        raise PermissionDeniedError("O proprietário não pode ser removido.")
    if target.id == actor.id:
        raise PermissionDeniedError("Você não pode remover a si mesmo.")

    repository.delete_user(db, target)


# --- Convites -------------------------------------------------------------


def create_invitation(
    db: Session, company: Company, email: str, sender: EmailSender
) -> Invitation:
    """Convida um colaborador para entrar como Operator (BR-003).

    O e-mail é enviado ANTES de persistir: se o envio falhar, nenhum convite
    órfão fica no banco. O token trafega apenas pelo link do e-mail.
    """
    if repository.get_user_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError("Este e-mail já pertence a um usuário.")
    if repository.get_pending_invitation(db, company.id, email) is not None:
        raise EmailAlreadyRegisteredError("Já existe um convite pendente para este e-mail.")

    settings = get_settings()
    token = generate_invitation_token()
    expires_at = datetime.now(UTC) + timedelta(
        hours=settings.invitation_expire_hours
    )

    link = f"{settings.frontend_url}/convite?token={token}"
    sender.send(
        to=email,
        subject=f"Você foi convidado para {company.name} no GuildBox",
        html=(
            f"<p>Você foi convidado para colaborar em <strong>{company.name}</strong>.</p>"
            f'<p><a href="{link}">Clique aqui para criar seu acesso</a>.</p>'
            f"<p>Este convite expira em {settings.invitation_expire_hours // 24} dias.</p>"
        ),
    )

    invitation = Invitation(
        company_id=company.id,
        email=email,
        token=token,
        status=InvitationStatus.PENDING,
        expires_at=expires_at,
    )
    return repository.save_invitation(db, invitation)


def list_pending_invitations(db: Session, company: Company) -> list[Invitation]:
    return repository.list_pending_invitations(db, company.id)


def revoke_invitation(
    db: Session, company: Company, invitation_id: uuid.UUID
) -> None:
    """Cancela um convite pendente. 404 se não for da empresa (isolamento)."""
    invitation = repository.get_invitation_for_company(db, company.id, invitation_id)
    if invitation is None:
        raise NotFoundError("Convite não encontrado.")
    if invitation.status != InvitationStatus.PENDING:
        raise InvitationError("Este convite não está mais pendente.")

    invitation.status = InvitationStatus.REVOKED
    repository.save_invitation(db, invitation)


def _valid_pending_invitation(db: Session, token: str) -> Invitation:
    """Resolve um convite utilizável a partir do token ou levanta erro.

    Um convite só serve se existir, estiver pendente e não tiver expirado.
    """
    invitation = repository.get_invitation_by_token(db, token)
    if invitation is None or invitation.status != InvitationStatus.PENDING:
        raise InvitationError("Convite inválido.")
    if invitation.expires_at < datetime.now(UTC):
        raise InvitationError("Convite expirado.")
    return invitation


def get_invitation_info(db: Session, token: str) -> tuple[str, str]:
    """Dados públicos do convite (email + nome da empresa) para o pré-cadastro."""
    invitation = _valid_pending_invitation(db, token)
    company = repository.get_company_by_id(db, invitation.company_id)
    if company is None:
        raise InvitationError("Convite inválido.")
    return invitation.email, company.name


def accept_invitation(
    db: Session, token: str, name: str, password_hash: str
) -> User:
    """Cria o Operator a partir de um convite válido, na mesma transação.

    A role é fixada em operator pelo servidor (o convidado não a escolhe). O
    convite é marcado como aceito para não poder ser reutilizado.
    """
    invitation = _valid_pending_invitation(db, token)
    if repository.get_user_by_email(db, invitation.email) is not None:
        raise EmailAlreadyRegisteredError("Este e-mail já pertence a um usuário.")

    user = User(
        company_id=invitation.company_id,
        name=name,
        email=invitation.email,
        password_hash=password_hash,
        role=UserRole.OPERATOR,
    )
    invitation.status = InvitationStatus.ACCEPTED

    db.add(user)
    db.add(invitation)
    db.commit()
    db.refresh(user)

    return user
