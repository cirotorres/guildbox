"""Regras das Bases de Conhecimento e associações publicadas dos Agents."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
from app.agents.models import Agent
from app.companies.models import Company
from app.core.exceptions import DomainError, NotFoundError
from app.knowledge import repository
from app.knowledge.models import (
    CatalogItem,
    CompanyRule,
    FrequentlyAskedQuestion,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    PriceMode,
    ProductDetails,
    ServiceDetails,
)
from app.knowledge.schemas import (
    CompanyRuleCreate,
    CompanyRuleOut,
    CompanyRuleUpdate,
    FAQCreate,
    FAQOut,
    FAQUpdate,
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    ProductCreate,
    ProductOut,
    ProductUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
)


class KnowledgeBaseConflictError(DomainError):
    status_code = 409


class CatalogItemConflictError(DomainError):
    status_code = 409


def _get_owned(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> KnowledgeBase:
    knowledge_base = repository.get_for_company(
        db, company.id, knowledge_base_id, for_update=for_update
    )
    if knowledge_base is None:
        raise NotFoundError("Base de Conhecimento não encontrada.")
    return knowledge_base


def _save_unique(db: Session, knowledge_base: KnowledgeBase) -> KnowledgeBase:
    try:
        return repository.save(db, knowledge_base)
    except IntegrityError as exc:
        db.rollback()
        raise KnowledgeBaseConflictError(
            "Já existe uma Base de Conhecimento com este nome."
        ) from exc


def create(
    db: Session, company: Company, data: KnowledgeBaseCreate
) -> KnowledgeBase:
    knowledge_base = KnowledgeBase(
        company_id=company.id,
        name=data.name,
        description=data.description,
        status=KnowledgeBaseStatus.ACTIVE,
    )
    return _save_unique(db, knowledge_base)


def list_bases(
    db: Session, company: Company, *, include_archived: bool = False
) -> list[KnowledgeBase]:
    return repository.list_by_company(
        db, company.id, include_archived=include_archived
    )


def get(db: Session, company: Company, knowledge_base_id: uuid.UUID) -> KnowledgeBase:
    return _get_owned(db, company, knowledge_base_id)


def update(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: KnowledgeBaseUpdate,
) -> KnowledgeBase:
    knowledge_base = _get_owned(db, company, knowledge_base_id, for_update=True)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("status") == KnowledgeBaseStatus.ARCHIVED:
        if repository.count_agent_associations(db, knowledge_base.id):
            raise KnowledgeBaseConflictError(
                "Desassocie esta Base de todos os Funcionários Virtuais antes de arquivá-la."
            )
    for field, value in changes.items():
        setattr(knowledge_base, field, value)
    return _save_unique(db, knowledge_base)


def validate_active_bases(
    db: Session,
    company: Company,
    knowledge_base_ids: list[uuid.UUID],
    *,
    for_update: bool = False,
) -> list[KnowledgeBase]:
    bases = repository.get_active_by_ids(
        db, company.id, knowledge_base_ids, for_update=for_update
    )
    if len(bases) != len(knowledge_base_ids):
        raise NotFoundError(
            "Uma ou mais Bases de Conhecimento não existem ou estão arquivadas."
        )
    return bases


def _get_owned_agent(
    db: Session, company: Company, agent_id: uuid.UUID, *, for_update: bool = False
) -> Agent:
    agent = agent_repository.get_for_company(
        db, company.id, agent_id, for_update=for_update
    )
    if agent is None:
        raise NotFoundError("Funcionário Virtual não encontrado.")
    return agent


def list_for_agent(
    db: Session, company: Company, agent_id: uuid.UUID
) -> list[KnowledgeBase]:
    _get_owned_agent(db, company, agent_id)
    return repository.list_for_agent(db, company.id, agent_id)


def replace_for_agent(
    db: Session,
    company: Company,
    agent_id: uuid.UUID,
    knowledge_base_ids: list[uuid.UUID],
) -> list[KnowledgeBase]:
    agent = _get_owned_agent(db, company, agent_id, for_update=True)
    bases = validate_active_bases(
        db, company, knowledge_base_ids, for_update=True
    )
    current_ids = set(repository.list_ids_for_agent(db, company.id, agent.id))
    target_ids = set(knowledge_base_ids)
    if current_ids == target_ids:
        return repository.list_for_agent(db, company.id, agent.id)

    repository.replace_for_agent(db, company.id, agent.id, knowledge_base_ids)
    agent.config_version += 1
    db.add(agent)
    db.commit()
    return bases


def _require_active_base(knowledge_base: KnowledgeBase) -> None:
    if knowledge_base.status != KnowledgeBaseStatus.ACTIVE:
        raise KnowledgeBaseConflictError(
            "Restaure a Base de Conhecimento antes de alterar seu conteúdo."
        )


def _rule_out(item: Knowledge, rule: CompanyRule) -> CompanyRuleOut:
    return CompanyRuleOut(
        id=item.id,
        company_id=item.company_id,
        knowledge_base_id=item.knowledge_base_id,
        title=rule.title,
        instruction=rule.instruction,
        priority=rule.priority,
        status=item.status,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _faq_out(item: Knowledge, faq: FrequentlyAskedQuestion) -> FAQOut:
    return FAQOut(
        id=item.id,
        company_id=item.company_id,
        knowledge_base_id=item.knowledge_base_id,
        question=faq.question,
        answer=faq.answer,
        status=item.status,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def create_company_rule(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: CompanyRuleCreate,
) -> CompanyRuleOut:
    knowledge_base = _get_owned(
        db, company, knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    item = Knowledge(
        id=uuid.uuid4(),
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        kind=KnowledgeKind.COMPANY_RULE,
        status=KnowledgeStatus.ACTIVE,
    )
    db.add(item)
    db.flush()
    rule = CompanyRule(
        knowledge_id=item.id,
        title=data.title,
        instruction=data.instruction,
        priority=data.priority,
    )
    knowledge_base.content_version += 1
    db.add(rule)
    db.add(knowledge_base)
    db.commit()
    db.refresh(item)
    db.refresh(rule)
    return _rule_out(item, rule)


def list_company_rules(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[CompanyRuleOut]:
    _get_owned(db, company, knowledge_base_id)
    rows = repository.list_company_rules(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [_rule_out(item, rule) for item, rule in rows]


def get_company_rule(
    db: Session, company: Company, knowledge_id: uuid.UUID
) -> CompanyRuleOut:
    row = repository.get_company_rule(db, company.id, knowledge_id)
    if row is None:
        raise NotFoundError("Regra da Empresa não encontrada.")
    return _rule_out(*row)


def update_company_rule(
    db: Session,
    company: Company,
    knowledge_id: uuid.UUID,
    data: CompanyRuleUpdate,
) -> CompanyRuleOut:
    initial = repository.get_company_rule(db, company.id, knowledge_id)
    if initial is None:
        raise NotFoundError("Regra da Empresa não encontrada.")
    knowledge_base = _get_owned(
        db, company, initial[0].knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    row = repository.get_company_rule(
        db, company.id, knowledge_id, for_update=True
    )
    if row is None:
        raise NotFoundError("Regra da Empresa não encontrada.")
    item, rule = row
    changes = data.model_dump(exclude_unset=True)
    changed = False
    if "status" in changes and item.status != changes.pop("status"):
        item.status = data.status
        changed = True
    for field, value in changes.items():
        if getattr(rule, field) != value:
            setattr(rule, field, value)
            changed = True
    if changed:
        item.updated_at = datetime.now(UTC)
        knowledge_base.content_version += 1
        db.add(item)
        db.add(rule)
        db.add(knowledge_base)
        db.commit()
        db.refresh(item)
        db.refresh(rule)
    return _rule_out(item, rule)


def create_faq(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: FAQCreate,
) -> FAQOut:
    knowledge_base = _get_owned(
        db, company, knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    item = Knowledge(
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        kind=KnowledgeKind.FAQ,
        status=KnowledgeStatus.ACTIVE,
    )
    db.add(item)
    db.flush()
    faq = FrequentlyAskedQuestion(
        knowledge_id=item.id,
        question=data.question,
        answer=data.answer,
    )
    knowledge_base.content_version += 1
    db.add(faq)
    db.add(knowledge_base)
    db.commit()
    db.refresh(item)
    db.refresh(faq)
    return _faq_out(item, faq)


def list_faqs(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[FAQOut]:
    _get_owned(db, company, knowledge_base_id)
    rows = repository.list_faqs(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [_faq_out(item, faq) for item, faq in rows]


def get_faq(db: Session, company: Company, knowledge_id: uuid.UUID) -> FAQOut:
    row = repository.get_faq(db, company.id, knowledge_id)
    if row is None:
        raise NotFoundError("Pergunta Frequente não encontrada.")
    return _faq_out(*row)


def update_faq(
    db: Session,
    company: Company,
    knowledge_id: uuid.UUID,
    data: FAQUpdate,
) -> FAQOut:
    initial = repository.get_faq(db, company.id, knowledge_id)
    if initial is None:
        raise NotFoundError("Pergunta Frequente não encontrada.")
    knowledge_base = _get_owned(
        db, company, initial[0].knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    row = repository.get_faq(db, company.id, knowledge_id, for_update=True)
    if row is None:
        raise NotFoundError("Pergunta Frequente não encontrada.")
    item, faq = row
    changes = data.model_dump(exclude_unset=True)
    changed = False
    if "status" in changes and item.status != changes.pop("status"):
        item.status = data.status
        changed = True
    for field, value in changes.items():
        if getattr(faq, field) != value:
            setattr(faq, field, value)
            changed = True
    if changed:
        item.updated_at = datetime.now(UTC)
        knowledge_base.content_version += 1
        db.add(item)
        db.add(faq)
        db.add(knowledge_base)
        db.commit()
        db.refresh(item)
        db.refresh(faq)
    return _faq_out(item, faq)


def _validate_catalog_price(
    price_mode: PriceMode | str, price_amount: Decimal | None
) -> None:
    mode = PriceMode(price_mode)
    if mode == PriceMode.ON_REQUEST and price_amount is not None:
        raise DomainError("Preço sob consulta não deve possuir valor.")
    if mode != PriceMode.ON_REQUEST and price_amount is None:
        raise DomainError("Preço fixo ou inicial exige um valor.")


def _catalog_values(data: ProductCreate | ServiceCreate) -> dict:
    return {
        "description": data.description,
        "category": data.category,
        "price_mode": data.price_mode,
        "price_amount": data.price_amount,
        "currency": data.currency,
        "availability": data.availability,
        "notes": data.notes,
    }


def _catalog_out_values(item: Knowledge, catalog: CatalogItem) -> dict:
    return {
        "id": item.id,
        "company_id": item.company_id,
        "knowledge_base_id": item.knowledge_base_id,
        "name": item.name,
        "description": catalog.description,
        "category": catalog.category,
        "price_mode": catalog.price_mode,
        "price_amount": catalog.price_amount,
        "currency": catalog.currency,
        "availability": catalog.availability,
        "notes": catalog.notes,
        "status": item.status,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _commit_catalog(db: Session, knowledge_name: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise CatalogItemConflictError(
            f"Já existe um item deste tipo chamado '{knowledge_name}' nesta base."
        ) from exc


def _flush_catalog_knowledge(
    db: Session, item: Knowledge, knowledge_name: str
) -> None:
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise CatalogItemConflictError(
            f"Já existe um item deste tipo chamado '{knowledge_name}' nesta base."
        ) from exc


def create_product(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: ProductCreate,
) -> ProductOut:
    knowledge_base = _get_owned(
        db, company, knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    item = Knowledge(
        id=uuid.uuid4(),
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        name=data.name,
        kind=KnowledgeKind.PRODUCT,
        status=KnowledgeStatus.ACTIVE,
    )
    _flush_catalog_knowledge(db, item, data.name)
    catalog = CatalogItem(knowledge_id=item.id, **_catalog_values(data))
    db.add(catalog)
    db.flush()
    product = ProductDetails(knowledge_id=item.id, sku=data.sku, unit=data.unit)
    knowledge_base.content_version += 1
    db.add_all([product, knowledge_base])
    _commit_catalog(db, data.name)
    db.refresh(item)
    db.refresh(catalog)
    db.refresh(product)
    return ProductOut(**_catalog_out_values(item, catalog), sku=product.sku, unit=product.unit)


def list_products(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[ProductOut]:
    _get_owned(db, company, knowledge_base_id)
    rows = repository.list_products(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [
        ProductOut(
            **_catalog_out_values(item, catalog),
            sku=product.sku,
            unit=product.unit,
        )
        for item, catalog, product in rows
    ]


def get_product(
    db: Session, company: Company, knowledge_id: uuid.UUID
) -> ProductOut:
    row = repository.get_product(db, company.id, knowledge_id)
    if row is None:
        raise NotFoundError("Produto não encontrado.")
    item, catalog, product = row
    return ProductOut(
        **_catalog_out_values(item, catalog), sku=product.sku, unit=product.unit
    )


def _apply_catalog_update(
    item: Knowledge,
    catalog: CatalogItem,
    changes: dict,
) -> tuple[bool, dict]:
    price_mode = changes.get("price_mode", catalog.price_mode)
    price_amount = (
        changes["price_amount"]
        if "price_amount" in changes
        else catalog.price_amount
    )
    _validate_catalog_price(price_mode, price_amount)

    changed = False
    if "name" in changes:
        value = changes.pop("name")
        if item.name != value:
            item.name = value
            changed = True
    if "status" in changes:
        value = changes.pop("status")
        if item.status != value:
            item.status = value
            changed = True
    catalog_fields = {
        "description",
        "category",
        "price_mode",
        "price_amount",
        "currency",
        "availability",
        "notes",
    }
    for field in catalog_fields & changes.keys():
        value = changes.pop(field)
        if getattr(catalog, field) != value:
            setattr(catalog, field, value)
            changed = True
    return changed, changes


def update_product(
    db: Session,
    company: Company,
    knowledge_id: uuid.UUID,
    data: ProductUpdate,
) -> ProductOut:
    initial = repository.get_product(db, company.id, knowledge_id)
    if initial is None:
        raise NotFoundError("Produto não encontrado.")
    knowledge_base = _get_owned(
        db, company, initial[0].knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    row = repository.get_product(db, company.id, knowledge_id, for_update=True)
    if row is None:
        raise NotFoundError("Produto não encontrado.")
    item, catalog, product = row
    changed, detail_changes = _apply_catalog_update(
        item, catalog, data.model_dump(exclude_unset=True)
    )
    for field, value in detail_changes.items():
        if getattr(product, field) != value:
            setattr(product, field, value)
            changed = True
    if changed:
        item.updated_at = datetime.now(UTC)
        knowledge_base.content_version += 1
        db.add_all([item, catalog, product, knowledge_base])
        _commit_catalog(db, item.name or "")
        db.refresh(item)
        db.refresh(catalog)
        db.refresh(product)
    return ProductOut(
        **_catalog_out_values(item, catalog), sku=product.sku, unit=product.unit
    )


def create_service(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: ServiceCreate,
) -> ServiceOut:
    knowledge_base = _get_owned(
        db, company, knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    item = Knowledge(
        id=uuid.uuid4(),
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        name=data.name,
        kind=KnowledgeKind.SERVICE,
        status=KnowledgeStatus.ACTIVE,
    )
    _flush_catalog_knowledge(db, item, data.name)
    catalog = CatalogItem(knowledge_id=item.id, **_catalog_values(data))
    db.add(catalog)
    db.flush()
    details = ServiceDetails(
        knowledge_id=item.id,
        duration_minutes=data.duration_minutes,
        requires_scheduling=data.requires_scheduling,
    )
    knowledge_base.content_version += 1
    db.add_all([details, knowledge_base])
    _commit_catalog(db, data.name)
    db.refresh(item)
    db.refresh(catalog)
    db.refresh(details)
    return ServiceOut(
        **_catalog_out_values(item, catalog),
        duration_minutes=details.duration_minutes,
        requires_scheduling=details.requires_scheduling,
    )


def list_services(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[ServiceOut]:
    _get_owned(db, company, knowledge_base_id)
    rows = repository.list_services(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [
        ServiceOut(
            **_catalog_out_values(item, catalog),
            duration_minutes=details.duration_minutes,
            requires_scheduling=details.requires_scheduling,
        )
        for item, catalog, details in rows
    ]


def get_service(
    db: Session, company: Company, knowledge_id: uuid.UUID
) -> ServiceOut:
    row = repository.get_service(db, company.id, knowledge_id)
    if row is None:
        raise NotFoundError("Serviço não encontrado.")
    item, catalog, details = row
    return ServiceOut(
        **_catalog_out_values(item, catalog),
        duration_minutes=details.duration_minutes,
        requires_scheduling=details.requires_scheduling,
    )


def update_service(
    db: Session,
    company: Company,
    knowledge_id: uuid.UUID,
    data: ServiceUpdate,
) -> ServiceOut:
    initial = repository.get_service(db, company.id, knowledge_id)
    if initial is None:
        raise NotFoundError("Serviço não encontrado.")
    knowledge_base = _get_owned(
        db, company, initial[0].knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    row = repository.get_service(db, company.id, knowledge_id, for_update=True)
    if row is None:
        raise NotFoundError("Serviço não encontrado.")
    item, catalog, details = row
    changed, detail_changes = _apply_catalog_update(
        item, catalog, data.model_dump(exclude_unset=True)
    )
    for field, value in detail_changes.items():
        if getattr(details, field) != value:
            setattr(details, field, value)
            changed = True
    if changed:
        item.updated_at = datetime.now(UTC)
        knowledge_base.content_version += 1
        db.add_all([item, catalog, details, knowledge_base])
        _commit_catalog(db, item.name or "")
        db.refresh(item)
        db.refresh(catalog)
        db.refresh(details)
    return ServiceOut(
        **_catalog_out_values(item, catalog),
        duration_minutes=details.duration_minutes,
        requires_scheduling=details.requires_scheduling,
    )
