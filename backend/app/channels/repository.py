"""Acesso a dados de Channel.

Toda consulta é escopada por company_id. Este é o ponto onde o isolamento
Multi-Tenant é aplicado nas queries: o service sempre passa o company_id
resolvido a partir do token (via api/deps.py), nunca um valor vindo do cliente.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.channels.models import Channel, ChannelType


def list_by_company(db: Session, company_id: uuid.UUID) -> list[Channel]:
    stmt = (
        select(Channel)
        .where(Channel.company_id == company_id)
        .order_by(Channel.created_at)
    )
    return list(db.scalars(stmt))


def get_for_company(
    db: Session, company_id: uuid.UUID, channel_id: uuid.UUID
) -> Channel | None:
    """Busca um canal garantindo que ele pertence à empresa.

    Retornar None para canal de outra empresa (em vez de encontrá-lo) é o que
    transforma o isolamento em 404 na camada de cima — nunca vazamos a
    existência de dados de outro tenant.
    """
    stmt = select(Channel).where(
        Channel.id == channel_id, Channel.company_id == company_id
    )
    return db.scalar(stmt)


def count_by_type(
    db: Session, company_id: uuid.UUID, type_: ChannelType
) -> int:
    """Quantos canais de um tipo a empresa já possui (para o limite de plano)."""
    stmt = select(func.count()).where(
        Channel.company_id == company_id, Channel.type == type_
    )
    return db.scalar(stmt) or 0


def save(db: Session, channel: Channel) -> Channel:
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


def delete(db: Session, channel: Channel) -> None:
    db.delete(channel)
    db.commit()
