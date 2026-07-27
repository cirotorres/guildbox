"""Persistência das credenciais temporárias de recuperação de senha."""

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.models import PasswordResetToken


def get_reset_token_for_update(
    db: Session, token_hash: str
) -> PasswordResetToken | None:
    stmt = (
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    return db.scalar(stmt)


def invalidate_active_reset_tokens(
    db: Session, user_id: uuid.UUID, used_at: datetime
) -> None:
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=used_at)
    )
