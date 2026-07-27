"""Regras de negócio de Channel.

Concentra as decisões de domínio: qual tipo de canal pode ser criado agora,
os limites do plano (BR-013..015) e o respeito ao isolamento por empresa. As
queries ficam no repository; as regras ficam aqui.
"""

import uuid

from sqlalchemy.orm import Session

from app.billing.plans import PlanLimits, limits_for
from app.channels import repository
from app.channels.models import Channel, ChannelType
from app.channels.schemas import ChannelCreate, ChannelUpdate
from app.companies.models import Company
from app.core.config import get_settings
from app.core.exceptions import DomainError, NotFoundError, PlanLimitError

# Só Instagram atende no MVP (roadmap, Fase 1). WhatsApp existe no enum por
# causa dos limites de plano, mas conectá-lo é funcionalidade da Fase 2.
_SUPPORTED_TYPES = {ChannelType.INSTAGRAM}


def _max_channels_for(limits: PlanLimits, type_: ChannelType) -> int:
    """Limite de canais de um tipo no plano (BR-013/014).

    Mapear tipo → campo do plano aqui mantém billing/plans.py como única fonte
    dos números (BR-015): este módulo só os consulta.
    """
    if type_ is ChannelType.INSTAGRAM:
        return limits.max_instagram_channels
    return limits.max_whatsapp_channels


def create_channel(db: Session, company: Company, data: ChannelCreate) -> Channel:
    """Conecta um novo canal à empresa, respeitando tipo suportado e plano.

    O canal nasce inativo (is_active=False): a empresa o ativa depois de
    conectar a conta externa.
    """
    if data.type not in _SUPPORTED_TYPES:
        raise DomainError(
            f"Canal {data.type.value} estará disponível na Fase 2. "
            "No momento apenas Instagram é suportado."
        )

    if get_settings().plan_limits_enabled:
        limit = _max_channels_for(limits_for(company.plan), data.type)
        current = repository.count_by_type(db, company.id, data.type)
        if current >= limit:
            raise PlanLimitError(f"Seu plano permite até {limit} canal(is) de {data.type.value}.")

    channel = Channel(
        company_id=company.id,
        type=data.type,
        name=data.name,
        is_active=False,
    )
    return repository.save(db, channel)


def _get_owned(db: Session, company: Company, channel_id: uuid.UUID) -> Channel:
    """Obtém um canal da empresa ou levanta 404 (isolamento Multi-Tenant)."""
    channel = repository.get_for_company(db, company.id, channel_id)
    if channel is None:
        raise NotFoundError("Canal não encontrado.")
    return channel


def get_channel(db: Session, company: Company, channel_id: uuid.UUID) -> Channel:
    return _get_owned(db, company, channel_id)


def list_channels(db: Session, company: Company) -> list[Channel]:
    return repository.list_by_company(db, company.id)


def update_channel(
    db: Session, company: Company, channel_id: uuid.UUID, data: ChannelUpdate
) -> Channel:
    """Aplica alterações parciais (renomear, ativar/desativar)."""
    channel = _get_owned(db, company, channel_id)

    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(channel, field, value)

    return repository.save(db, channel)


def delete_channel(db: Session, company: Company, channel_id: uuid.UUID) -> None:
    channel = _get_owned(db, company, channel_id)
    if channel.external_account_id or channel.connection_status == "pending":
        raise DomainError(
            "Desconecte ou conclua a conexão externa antes de remover o canal."
        )
    repository.delete(db, channel)
