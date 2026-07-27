"""Acesso a dados de Company e User.

O repository concentra as queries SQLAlchemy. Isolar isto do service mantém
a regra de negócio livre de detalhes de ORM e facilita testar/evoluir as
consultas sem tocar na lógica.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.companies.models import Company, Invitation, InvitationStatus, User


def get_user_by_email(db: Session, email: str, *, for_update: bool = False) -> User | None:
    stmt = select(User).where(User.email == email)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_company_by_id(db: Session, company_id: uuid.UUID) -> Company | None:
    return db.get(Company, company_id)


def get_company_by_zernio_profile(db: Session, profile_id: str) -> Company | None:
    return db.scalar(select(Company).where(Company.zernio_profile_id == profile_id))


def save_company(db: Session, company: Company) -> Company:
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


# --- Usuários da empresa (gestão de equipe) ------------------------------


def list_users_by_company(db: Session, company_id: uuid.UUID) -> list[User]:
    stmt = select(User).where(User.company_id == company_id).order_by(User.created_at)
    return list(db.scalars(stmt))


def get_user_for_company(db: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> User | None:
    """Busca um usuário garantindo que ele pertence à empresa (isolamento)."""
    stmt = select(User).where(User.id == user_id, User.company_id == company_id)
    return db.scalar(stmt)


def delete_user(db: Session, user: User) -> None:
    db.delete(user)
    db.commit()


# --- Convites ------------------------------------------------------------


def get_invitation_by_token(db: Session, token: str) -> Invitation | None:
    return db.scalar(select(Invitation).where(Invitation.token == token))


def get_pending_invitation(db: Session, company_id: uuid.UUID, email: str) -> Invitation | None:
    stmt = select(Invitation).where(
        Invitation.company_id == company_id,
        Invitation.email == email,
        Invitation.status == InvitationStatus.PENDING,
    )
    return db.scalar(stmt)


def get_invitation_for_company(
    db: Session, company_id: uuid.UUID, invitation_id: uuid.UUID
) -> Invitation | None:
    stmt = select(Invitation).where(
        Invitation.id == invitation_id, Invitation.company_id == company_id
    )
    return db.scalar(stmt)


def list_pending_invitations(db: Session, company_id: uuid.UUID) -> list[Invitation]:
    stmt = (
        select(Invitation)
        .where(
            Invitation.company_id == company_id,
            Invitation.status == InvitationStatus.PENDING,
        )
        .order_by(Invitation.created_at)
    )
    return list(db.scalars(stmt))


def save_invitation(db: Session, invitation: Invitation) -> Invitation:
    db.add(invitation)
    db.commit()
    db.refresh(invitation)
    return invitation
