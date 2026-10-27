"""Persistência das Bases de Conhecimento e suas associações."""

import uuid

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.knowledge.models import (
    CatalogItem,
    CustomerPolicy,
    FrequentlyAskedQuestion,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    ProductDetails,
    ServiceDetails,
    agent_knowledge_bases,
)


def list_by_company(
    db: Session, company_id: uuid.UUID, *, include_archived: bool = False
) -> list[KnowledgeBase]:
    stmt = select(KnowledgeBase).where(KnowledgeBase.company_id == company_id)
    if not include_archived:
        stmt = stmt.where(KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE)
    return list(db.scalars(stmt.order_by(KnowledgeBase.name)))


def get_for_company(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> KnowledgeBase | None:
    stmt = select(KnowledgeBase).where(
        KnowledgeBase.id == knowledge_base_id,
        KnowledgeBase.company_id == company_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def get_active_by_ids(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_ids: list[uuid.UUID],
    *,
    for_update: bool = False,
) -> list[KnowledgeBase]:
    if not knowledge_base_ids:
        return []
    stmt = select(KnowledgeBase).where(
        KnowledgeBase.company_id == company_id,
        KnowledgeBase.id.in_(knowledge_base_ids),
        KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
    )
    if for_update:
        stmt = stmt.with_for_update()
    return list(db.scalars(stmt.order_by(KnowledgeBase.name)))


def save(db: Session, knowledge_base: KnowledgeBase) -> KnowledgeBase:
    db.add(knowledge_base)
    db.commit()
    db.refresh(knowledge_base)
    return knowledge_base


def list_for_agent(
    db: Session, company_id: uuid.UUID, agent_id: uuid.UUID
) -> list[KnowledgeBase]:
    stmt = (
        select(KnowledgeBase)
        .join(
            agent_knowledge_bases,
            agent_knowledge_bases.c.knowledge_base_id == KnowledgeBase.id,
        )
        .where(
            agent_knowledge_bases.c.company_id == company_id,
            agent_knowledge_bases.c.agent_id == agent_id,
            KnowledgeBase.company_id == company_id,
        )
        .order_by(KnowledgeBase.name)
    )
    return list(db.scalars(stmt))


def list_ids_for_agent(
    db: Session, company_id: uuid.UUID, agent_id: uuid.UUID
) -> list[uuid.UUID]:
    stmt = select(agent_knowledge_bases.c.knowledge_base_id).where(
        agent_knowledge_bases.c.company_id == company_id,
        agent_knowledge_bases.c.agent_id == agent_id,
    )
    return list(db.scalars(stmt))


def replace_for_agent(
    db: Session,
    company_id: uuid.UUID,
    agent_id: uuid.UUID,
    knowledge_base_ids: list[uuid.UUID],
) -> None:
    db.execute(
        delete(agent_knowledge_bases).where(
            agent_knowledge_bases.c.company_id == company_id,
            agent_knowledge_bases.c.agent_id == agent_id,
        )
    )
    if knowledge_base_ids:
        db.execute(
            insert(agent_knowledge_bases),
            [
                {
                    "company_id": company_id,
                    "agent_id": agent_id,
                    "knowledge_base_id": knowledge_base_id,
                }
                for knowledge_base_id in knowledge_base_ids
            ],
        )


def count_agent_associations(db: Session, knowledge_base_id: uuid.UUID) -> int:
    stmt = select(func.count()).where(
        agent_knowledge_bases.c.knowledge_base_id == knowledge_base_id
    )
    return db.scalar(stmt) or 0


def list_policies(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[tuple[Knowledge, CustomerPolicy]]:
    stmt = (
        select(Knowledge, CustomerPolicy)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == knowledge_base_id,
            Knowledge.kind == KnowledgeKind.POLICY,
        )
        .order_by(CustomerPolicy.priority, CustomerPolicy.title)
    )
    if not include_archived:
        stmt = stmt.where(Knowledge.status == KnowledgeStatus.ACTIVE)
    return list(db.execute(stmt).tuples())


def get_policy(
    db: Session,
    company_id: uuid.UUID,
    knowledge_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> tuple[Knowledge, CustomerPolicy] | None:
    stmt = (
        select(Knowledge, CustomerPolicy)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(
            Knowledge.id == knowledge_id,
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.POLICY,
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.execute(stmt).tuples().first()


def list_faqs(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[tuple[Knowledge, FrequentlyAskedQuestion]]:
    stmt = (
        select(Knowledge, FrequentlyAskedQuestion)
        .join(
            FrequentlyAskedQuestion,
            FrequentlyAskedQuestion.knowledge_id == Knowledge.id,
        )
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == knowledge_base_id,
            Knowledge.kind == KnowledgeKind.FAQ,
        )
        .order_by(FrequentlyAskedQuestion.question)
    )
    if not include_archived:
        stmt = stmt.where(Knowledge.status == KnowledgeStatus.ACTIVE)
    return list(db.execute(stmt).tuples())


def get_faq(
    db: Session,
    company_id: uuid.UUID,
    knowledge_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> tuple[Knowledge, FrequentlyAskedQuestion] | None:
    stmt = (
        select(Knowledge, FrequentlyAskedQuestion)
        .join(
            FrequentlyAskedQuestion,
            FrequentlyAskedQuestion.knowledge_id == Knowledge.id,
        )
        .where(
            Knowledge.id == knowledge_id,
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.FAQ,
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.execute(stmt).tuples().first()


def list_products(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[tuple[Knowledge, CatalogItem, ProductDetails]]:
    stmt = (
        select(Knowledge, CatalogItem, ProductDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ProductDetails, ProductDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == knowledge_base_id,
            Knowledge.kind == KnowledgeKind.PRODUCT,
        )
        .order_by(Knowledge.name)
    )
    if not include_archived:
        stmt = stmt.where(Knowledge.status == KnowledgeStatus.ACTIVE)
    return list(db.execute(stmt).tuples())


def get_product(
    db: Session,
    company_id: uuid.UUID,
    knowledge_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> tuple[Knowledge, CatalogItem, ProductDetails] | None:
    stmt = (
        select(Knowledge, CatalogItem, ProductDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ProductDetails, ProductDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.id == knowledge_id,
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.PRODUCT,
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.execute(stmt).tuples().first()


def list_services(
    db: Session,
    company_id: uuid.UUID,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[tuple[Knowledge, CatalogItem, ServiceDetails]]:
    stmt = (
        select(Knowledge, CatalogItem, ServiceDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == knowledge_base_id,
            Knowledge.kind == KnowledgeKind.SERVICE,
        )
        .order_by(Knowledge.name)
    )
    if not include_archived:
        stmt = stmt.where(Knowledge.status == KnowledgeStatus.ACTIVE)
    return list(db.execute(stmt).tuples())


def get_service(
    db: Session,
    company_id: uuid.UUID,
    knowledge_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> tuple[Knowledge, CatalogItem, ServiceDetails] | None:
    stmt = (
        select(Knowledge, CatalogItem, ServiceDetails)
        .join(CatalogItem, CatalogItem.knowledge_id == Knowledge.id)
        .join(ServiceDetails, ServiceDetails.knowledge_id == Knowledge.id)
        .where(
            Knowledge.id == knowledge_id,
            Knowledge.company_id == company_id,
            Knowledge.kind == KnowledgeKind.SERVICE,
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    return db.execute(stmt).tuples().first()
