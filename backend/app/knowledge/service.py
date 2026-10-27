"""Regras das Bases de Conhecimento e associações publicadas dos Agents."""

import uuid
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy import update as sql_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import repository as agent_repository
from app.agents.models import Agent
from app.companies import profile as company_profile
from app.companies.models import Company
from app.core.database import atomic, commit_or_flush
from app.core.exceptions import DomainError, NotFoundError
from app.knowledge import repository
from app.knowledge.models import (
    CatalogItem,
    CustomerPolicy,
    FrequentlyAskedQuestion,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeOnboardingPublication,
    KnowledgeOnboardingPublicationAction,
    KnowledgeOnboardingPublicationTargetKind,
    KnowledgeOnboardingRun,
    KnowledgeOnboardingRunStatus,
    KnowledgeStatus,
    PriceMode,
    ProductDetails,
    ServiceDetails,
)
from app.knowledge.onboarding import (
    DEFAULT_TEMPLATE_CODE,
    DEFAULT_TEMPLATE_VERSION,
    build_onboarding_preview,
)
from app.knowledge.onboarding_templates import (
    OnboardingTemplateDefinition,
    OnboardingTemplateNotFoundError,
    get_onboarding_template,
    list_onboarding_templates,
)
from app.knowledge.schemas import (
    FAQCreate,
    FAQOut,
    FAQUpdate,
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeOnboardingPreviewCatalogItem,
    KnowledgeOnboardingPreviewOut,
    KnowledgeOnboardingPublishOut,
    KnowledgeOnboardingRunCreate,
    KnowledgeOnboardingRunOut,
    KnowledgeOnboardingRunUpdate,
    KnowledgeOnboardingTemplateDefinitionOut,
    KnowledgeStructuredIndexOut,
    KnowledgeStructuredIndexQueuedOut,
    PolicyCreate,
    PolicyOut,
    PolicyUpdate,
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


class KnowledgeOnboardingConflictError(DomainError):
    status_code = 409


class KnowledgeOnboardingTemplateNotFoundError(NotFoundError):
    pass


class OutdatedOnboardingTemplateError(DomainError):
    status_code = 422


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


def _repair_orphan_reindex(db: Session, company: Company) -> None:
    """Leitura da Base também recupera reindexação órfã da Company (E4)."""
    from app.knowledge.structured_indexing import reconcile_structured_indexes

    reconcile_structured_indexes(db, company_id=company.id)


def list_bases(
    db: Session, company: Company, *, include_archived: bool = False
) -> list[KnowledgeBase]:
    _repair_orphan_reindex(db, company)
    return repository.list_by_company(
        db, company.id, include_archived=include_archived
    )


def get(db: Session, company: Company, knowledge_base_id: uuid.UUID) -> KnowledgeBase:
    _repair_orphan_reindex(db, company)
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
        # Valida o estado final: a Base principal precisa continuar ativa.
        if knowledge_base.is_primary:
            raise KnowledgeBaseConflictError(
                "A Base principal não pode ser arquivada. "
                "Marque outra Base como principal antes."
            )
        if changes.get("is_primary"):
            raise KnowledgeBaseConflictError("A Base principal não pode ser arquivada.")
        if repository.count_agent_associations(db, knowledge_base.id):
            raise KnowledgeBaseConflictError(
                "Desassocie esta Base de todos os Funcionários Virtuais antes de arquivá-la."
            )
    if changes.pop("is_primary", None) and not knowledge_base.is_primary:
        if knowledge_base.status != KnowledgeBaseStatus.ACTIVE:
            raise KnowledgeBaseConflictError(
                "Restaure a Base de Conhecimento antes de marcá-la como principal."
            )
        _clear_primary_mark(db, company)
        knowledge_base.is_primary = True
    for field, value in changes.items():
        setattr(knowledge_base, field, value)
    return _save_unique(db, knowledge_base)


PRIMARY_BASE_NAME = "Conhecimento principal"


def ensure_primary_base(db: Session, company: Company) -> KnowledgeBase:
    """Devolve a Base principal ativa, criando "Conhecimento principal" se faltar."""
    primary = _active_primary_base(db, company)
    if primary is not None:
        return primary
    _clear_primary_mark(db, company)
    knowledge_base = KnowledgeBase(
        company_id=company.id,
        name=_available_primary_name(db, company),
        status=KnowledgeBaseStatus.ACTIVE,
        is_primary=True,
    )
    try:
        # Savepoint: o conflito não desfaz a transação de quem chamou.
        with db.begin_nested():
            db.add(knowledge_base)
    except IntegrityError:
        # Outra requisição criou a principal (ou o nome) ao mesmo tempo.
        primary = _active_primary_base(db, company)
        if primary is None:
            raise
        return primary
    commit_or_flush(db)
    db.refresh(knowledge_base)
    return knowledge_base


def _active_primary_base(db: Session, company: Company) -> KnowledgeBase | None:
    return db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company.id,
            KnowledgeBase.is_primary.is_(True),
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    )


def _clear_primary_mark(db: Session, company: Company) -> None:
    db.execute(
        sql_update(KnowledgeBase)
        .where(KnowledgeBase.company_id == company.id, KnowledgeBase.is_primary.is_(True))
        .values(is_primary=False)
    )
    db.flush()


def _available_primary_name(db: Session, company: Company) -> str:
    taken = set(
        db.scalars(
            select(func.lower(KnowledgeBase.name)).where(KnowledgeBase.company_id == company.id)
        )
    )
    name = PRIMARY_BASE_NAME
    suffix = 2
    while name.lower() in taken:
        name = f"{PRIMARY_BASE_NAME} ({suffix})"
        suffix += 1
    return name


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


def _bump_content_version(db: Session, knowledge_base: KnowledgeBase) -> None:
    from app.knowledge.structured_indexing import bump_index_version

    bump_index_version(db, knowledge_base)


def _policy_out(item: Knowledge, policy: CustomerPolicy) -> PolicyOut:
    return PolicyOut(
        id=item.id,
        company_id=item.company_id,
        knowledge_base_id=item.knowledge_base_id,
        title=policy.title,
        content=policy.content,
        category=policy.category,
        priority=policy.priority,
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


def create_policy(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    data: PolicyCreate,
) -> PolicyOut:
    knowledge_base = _get_owned(
        db, company, knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    item = Knowledge(
        id=uuid.uuid4(),
        company_id=company.id,
        knowledge_base_id=knowledge_base.id,
        kind=KnowledgeKind.POLICY,
        status=KnowledgeStatus.ACTIVE,
    )
    db.add(item)
    db.flush()
    policy = CustomerPolicy(
        knowledge_id=item.id,
        title=data.title,
        content=data.content,
        category=data.category,
        priority=data.priority,
    )
    _bump_content_version(db, knowledge_base)
    db.add(policy)
    db.add(knowledge_base)
    commit_or_flush(db)
    db.refresh(item)
    db.refresh(policy)
    return _policy_out(item, policy)


def list_policies(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    *,
    include_archived: bool = False,
) -> list[PolicyOut]:
    _get_owned(db, company, knowledge_base_id)
    rows = repository.list_policies(
        db,
        company.id,
        knowledge_base_id,
        include_archived=include_archived,
    )
    return [_policy_out(item, policy) for item, policy in rows]


def get_policy(db: Session, company: Company, knowledge_id: uuid.UUID) -> PolicyOut:
    row = repository.get_policy(db, company.id, knowledge_id)
    if row is None:
        raise NotFoundError("Política não encontrada.")
    return _policy_out(*row)


def update_policy(
    db: Session,
    company: Company,
    knowledge_id: uuid.UUID,
    data: PolicyUpdate,
) -> PolicyOut:
    initial = repository.get_policy(db, company.id, knowledge_id)
    if initial is None:
        raise NotFoundError("Política não encontrada.")
    knowledge_base = _get_owned(
        db, company, initial[0].knowledge_base_id, for_update=True
    )
    _require_active_base(knowledge_base)
    row = repository.get_policy(db, company.id, knowledge_id, for_update=True)
    if row is None:
        raise NotFoundError("Política não encontrada.")
    item, policy = row
    changes = data.model_dump(exclude_unset=True)
    changed = False
    if "status" in changes and item.status != changes.pop("status"):
        item.status = data.status
        changed = True
    for field, value in changes.items():
        if getattr(policy, field) != value:
            setattr(policy, field, value)
            changed = True
    if changed:
        item.updated_at = datetime.now(UTC)
        _bump_content_version(db, knowledge_base)
        db.add(item)
        db.add(policy)
        db.add(knowledge_base)
        commit_or_flush(db)
        db.refresh(item)
        db.refresh(policy)
    return _policy_out(item, policy)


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
    _bump_content_version(db, knowledge_base)
    db.add(faq)
    db.add(knowledge_base)
    commit_or_flush(db)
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
        _bump_content_version(db, knowledge_base)
        db.add(item)
        db.add(faq)
        db.add(knowledge_base)
        commit_or_flush(db)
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
        commit_or_flush(db)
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
    _bump_content_version(db, knowledge_base)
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
        _bump_content_version(db, knowledge_base)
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
    _bump_content_version(db, knowledge_base)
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
        _bump_content_version(db, knowledge_base)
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


def _run_out(run: KnowledgeOnboardingRun) -> KnowledgeOnboardingRunOut:
    behavior = (run.generated_preview or {}).get("agent_behavior")
    pending = (
        run.status == KnowledgeOnboardingRunStatus.PUBLISHED
        and bool(behavior)
        and run.agent_behavior_applied_at is None
    )
    return KnowledgeOnboardingRunOut.model_validate(run).model_copy(
        update={"agent_behavior_pending": pending}
    )


def _open_draft(db: Session, company: Company) -> KnowledgeOnboardingRun | None:
    return db.scalar(
        select(KnowledgeOnboardingRun).where(
            KnowledgeOnboardingRun.company_id == company.id,
            KnowledgeOnboardingRun.status.in_(
                [KnowledgeOnboardingRunStatus.DRAFT, KnowledgeOnboardingRunStatus.READY_TO_PUBLISH]
            ),
        )
    )


def _draft_conflict(draft: KnowledgeOnboardingRun) -> KnowledgeOnboardingConflictError:
    message = "Já existe um rascunho de onboarding. Continue ou publique o rascunho atual."
    return KnowledgeOnboardingConflictError(
        message, detail={"message": message, "draft_run_id": str(draft.id)}
    )


def _new_draft(
    db: Session, company: Company, answers: dict, template: OnboardingTemplateDefinition
) -> KnowledgeOnboardingRun:
    if (draft := _open_draft(db, company)) is not None:
        raise _draft_conflict(draft)
    preview = build_onboarding_preview(answers, template)
    run = KnowledgeOnboardingRun(
        company_id=company.id,
        knowledge_base_id=None,
        template_code=template.code,
        template_version=template.version,
        status=KnowledgeOnboardingRunStatus.DRAFT,
        answers=answers,
        generated_preview=preview.model_dump(mode="json"),
        completion_score=preview.completion_score,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        # Outro rascunho foi criado ao mesmo tempo (índice único por Company).
        db.rollback()
        draft = _open_draft(db, company)
        if draft is None:
            raise
        raise _draft_conflict(draft) from None
    db.refresh(run)
    return run


def create_onboarding_run(
    db: Session,
    company: Company,
    data: KnowledgeOnboardingRunCreate,
) -> KnowledgeOnboardingRunOut:
    # Explícito e antes de carregar o template: v1 continua legível, mas não
    # gera novas execuções.
    if (data.template_code, data.template_version) != (
        DEFAULT_TEMPLATE_CODE,
        DEFAULT_TEMPLATE_VERSION,
    ):
        raise OutdatedOnboardingTemplateError(
            f"Template de onboarding desatualizado. Use {DEFAULT_TEMPLATE_CODE}."
        )
    template = _onboarding_template(data.template_code)
    return _run_out(_new_draft(db, company, data.answers, template))


def list_templates() -> list[KnowledgeOnboardingTemplateDefinitionOut]:
    return [
        KnowledgeOnboardingTemplateDefinitionOut.model_validate(
            template.model_dump()
        )
        for template in list_onboarding_templates()
    ]


def _onboarding_template(code: str) -> OnboardingTemplateDefinition:
    try:
        return get_onboarding_template(code)
    except OnboardingTemplateNotFoundError as exc:
        raise KnowledgeOnboardingTemplateNotFoundError(
            "Template de onboarding não encontrado."
        ) from exc


def get_template(code: str) -> KnowledgeOnboardingTemplateDefinitionOut:
    return KnowledgeOnboardingTemplateDefinitionOut.model_validate(
        _onboarding_template(code).model_dump()
    )


def create_onboarding_revision(
    db: Session, company: Company, run_id: uuid.UUID
) -> KnowledgeOnboardingRunOut:
    """Novo rascunho no template atual a partir de um run publicado."""
    source = _get_onboarding_run(db, company, run_id)
    if source.status != KnowledgeOnboardingRunStatus.PUBLISHED:
        raise KnowledgeOnboardingConflictError(
            "Só é possível criar revisão a partir de um onboarding publicado."
        )
    template = _onboarding_template(DEFAULT_TEMPLATE_CODE)
    codes = {question.code for section in template.sections for question in section.questions}
    # Runs v1 podem ter códigos que o template atual não conhece.
    answers = {code: value for code, value in (source.answers or {}).items() if code in codes}
    return _run_out(_new_draft(db, company, answers, template))


def list_onboarding_runs(db: Session, company: Company) -> list[KnowledgeOnboardingRunOut]:
    stmt = (
        select(KnowledgeOnboardingRun)
        .where(KnowledgeOnboardingRun.company_id == company.id)
        .order_by(KnowledgeOnboardingRun.created_at.desc())
    )
    return [_run_out(run) for run in db.scalars(stmt)]


def _get_onboarding_run(
    db: Session,
    company: Company,
    run_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> KnowledgeOnboardingRun:
    stmt = select(KnowledgeOnboardingRun).where(
        KnowledgeOnboardingRun.id == run_id,
        KnowledgeOnboardingRun.company_id == company.id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    run = db.scalar(stmt)
    if run is None:
        raise NotFoundError("Execução de onboarding não encontrada.")
    return run


def get_onboarding_run(
    db: Session, company: Company, run_id: uuid.UUID
) -> KnowledgeOnboardingRunOut:
    return _run_out(_get_onboarding_run(db, company, run_id))


def update_onboarding_run(
    db: Session,
    company: Company,
    run_id: uuid.UUID,
    data: KnowledgeOnboardingRunUpdate,
) -> KnowledgeOnboardingRunOut:
    run = _get_onboarding_run(db, company, run_id, for_update=True)
    if run.status in (
        KnowledgeOnboardingRunStatus.PUBLISHED,
        KnowledgeOnboardingRunStatus.ARCHIVED,
    ):
        raise KnowledgeOnboardingConflictError(
            "Crie uma nova revisão para alterar um onboarding já publicado."
        )
    preview = build_onboarding_preview(data.answers, _onboarding_template(run.template_code))
    run.answers = data.answers
    run.generated_preview = preview.model_dump(mode="json")
    run.completion_score = preview.completion_score
    run.status = KnowledgeOnboardingRunStatus.DRAFT
    db.add(run)
    db.commit()
    db.refresh(run)
    return _run_out(run)


def preview_onboarding_run(
    db: Session, company: Company, run_id: uuid.UUID
) -> KnowledgeOnboardingPreviewOut:
    run = _get_onboarding_run(db, company, run_id, for_update=True)
    preview = build_onboarding_preview(run.answers, _onboarding_template(run.template_code))
    run.generated_preview = preview.model_dump(mode="json")
    run.completion_score = preview.completion_score
    if run.status in (KnowledgeOnboardingRunStatus.DRAFT,):
        run.status = KnowledgeOnboardingRunStatus.READY_TO_PUBLISH
    db.add(run)
    db.commit()
    return preview


def _latest_publication_for_source(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    source_code: str,
    target_kind: KnowledgeOnboardingPublicationTargetKind,
) -> KnowledgeOnboardingPublication | None:
    stmt = (
        select(KnowledgeOnboardingPublication)
        .where(
            KnowledgeOnboardingPublication.company_id == company.id,
            KnowledgeOnboardingPublication.knowledge_base_id == knowledge_base_id,
            KnowledgeOnboardingPublication.source_code == source_code,
            KnowledgeOnboardingPublication.target_kind == target_kind,
            KnowledgeOnboardingPublication.target_id.is_not(None),
        )
        .order_by(KnowledgeOnboardingPublication.created_at.desc())
    )
    return db.scalar(stmt)


def _record_publication(
    db: Session,
    company: Company,
    run: KnowledgeOnboardingRun,
    *,
    source_code: str,
    target_kind: KnowledgeOnboardingPublicationTargetKind,
    target_id: uuid.UUID | None,
    action: KnowledgeOnboardingPublicationAction,
) -> None:
    db.add(
        KnowledgeOnboardingPublication(
            company_id=company.id,
            run_id=run.id,
            knowledge_base_id=run.published_base_id,
            source_code=source_code,
            target_kind=target_kind,
            target_id=target_id,
            action=action,
        )
    )
    commit_or_flush(db)


def _catalog_create_schema(
    item: KnowledgeOnboardingPreviewCatalogItem,
) -> ProductCreate | ServiceCreate:
    payload = {
        "name": item.name,
        "description": item.description,
        "category": item.category,
        "price_mode": item.price_mode,
        "price_amount": item.price_amount,
        "currency": item.currency,
        "availability": item.availability,
        "notes": item.notes,
    }
    if item.kind == "product":
        return ProductCreate(**payload, sku=item.sku, unit=item.unit)
    return ServiceCreate(
        **payload,
        duration_minutes=item.duration_minutes,
        requires_scheduling=item.requires_scheduling,
    )


def _catalog_update_schema(
    item: KnowledgeOnboardingPreviewCatalogItem,
) -> ProductUpdate | ServiceUpdate:
    payload = {
        "name": item.name,
        "description": item.description,
        "category": item.category,
        "price_mode": item.price_mode,
        "price_amount": item.price_amount,
        "currency": item.currency,
        "availability": item.availability,
        "notes": item.notes,
    }
    if item.kind == "product":
        return ProductUpdate(**payload, sku=item.sku, unit=item.unit)
    return ServiceUpdate(
        **payload,
        duration_minutes=item.duration_minutes,
        requires_scheduling=item.requires_scheduling,
    )


def _find_catalog_id_by_name(
    db: Session,
    company: Company,
    knowledge_base_id: uuid.UUID,
    item: KnowledgeOnboardingPreviewCatalogItem,
) -> uuid.UUID | None:
    stmt = select(Knowledge.id).where(
        Knowledge.company_id == company.id,
        Knowledge.knowledge_base_id == knowledge_base_id,
        Knowledge.kind == KnowledgeKind(item.kind),
        Knowledge.name.is_not(None),
        func.lower(Knowledge.name) == item.name.lower(),
    )
    return db.scalar(stmt)


@dataclass
class _PublishTally:
    created: int = 0
    updated: int = 0
    target_ids: list[uuid.UUID] = dataclass_field(default_factory=list)

    def record(self, target_id: uuid.UUID, action: KnowledgeOnboardingPublicationAction) -> None:
        self.target_ids.append(target_id)
        if action == KnowledgeOnboardingPublicationAction.CREATED:
            self.created += 1
        else:
            self.updated += 1


def _publish_policies(
    db: Session,
    company: Company,
    run: KnowledgeOnboardingRun,
    preview: KnowledgeOnboardingPreviewOut,
    tally: _PublishTally,
) -> None:
    for policy in preview.policies:
        publication = _latest_publication_for_source(
            db,
            company,
            run.published_base_id,
            policy.source_code,
            KnowledgeOnboardingPublicationTargetKind.POLICY,
        )
        if publication and publication.target_id:
            output = update_policy(
                db,
                company,
                publication.target_id,
                PolicyUpdate(
                    title=policy.title,
                    content=policy.content,
                    category=policy.category,
                    status=KnowledgeStatus.ACTIVE,
                ),
            )
            action = KnowledgeOnboardingPublicationAction.UPDATED
        else:
            output = create_policy(
                db,
                company,
                run.published_base_id,
                PolicyCreate(title=policy.title, content=policy.content, category=policy.category),
            )
            action = KnowledgeOnboardingPublicationAction.CREATED
        tally.record(output.id, action)
        _record_publication(
            db,
            company,
            run,
            source_code=policy.source_code,
            target_kind=KnowledgeOnboardingPublicationTargetKind.POLICY,
            target_id=output.id,
            action=action,
        )


def _publish_faqs(
    db: Session,
    company: Company,
    run: KnowledgeOnboardingRun,
    preview: KnowledgeOnboardingPreviewOut,
    tally: _PublishTally,
) -> None:
    for faq in preview.faqs:
        publication = _latest_publication_for_source(
            db,
            company,
            run.published_base_id,
            faq.source_code,
            KnowledgeOnboardingPublicationTargetKind.FAQ,
        )
        if publication and publication.target_id:
            output = update_faq(
                db,
                company,
                publication.target_id,
                FAQUpdate(question=faq.question, answer=faq.answer, status=KnowledgeStatus.ACTIVE),
            )
            action = KnowledgeOnboardingPublicationAction.UPDATED
        else:
            output = create_faq(
                db,
                company,
                run.published_base_id,
                FAQCreate(question=faq.question, answer=faq.answer),
            )
            action = KnowledgeOnboardingPublicationAction.CREATED
        tally.record(output.id, action)
        _record_publication(
            db,
            company,
            run,
            source_code=faq.source_code,
            target_kind=KnowledgeOnboardingPublicationTargetKind.FAQ,
            target_id=output.id,
            action=action,
        )


def _publish_catalog(
    db: Session,
    company: Company,
    run: KnowledgeOnboardingRun,
    preview: KnowledgeOnboardingPreviewOut,
    tally: _PublishTally,
) -> None:
    for item in [*preview.products, *preview.services]:
        is_product = item.kind == "product"
        target_kind = (
            KnowledgeOnboardingPublicationTargetKind.PRODUCT
            if is_product
            else KnowledgeOnboardingPublicationTargetKind.SERVICE
        )
        target_id = _find_catalog_id_by_name(db, company, run.published_base_id, item)
        if target_id:
            update_item = update_product if is_product else update_service
            output = update_item(
                db, company, target_id, _catalog_update_schema(item)  # type: ignore[arg-type]
            )
            action = KnowledgeOnboardingPublicationAction.UPDATED
        else:
            create_item = create_product if is_product else create_service
            output = create_item(
                db,
                company,
                run.published_base_id,
                _catalog_create_schema(item),  # type: ignore[arg-type]
            )
            action = KnowledgeOnboardingPublicationAction.CREATED
        tally.record(output.id, action)
        _record_publication(
            db,
            company,
            run,
            source_code=item.source_code,
            target_kind=target_kind,
            target_id=output.id,
            action=action,
        )


def publish_onboarding_run(
    db: Session,
    company: Company,
    run_id: uuid.UUID,
) -> KnowledgeOnboardingPublishOut:
    # Uma transação só: o lock do run vale até o run estar `published`, e
    # falha em qualquer etapa desfaz Perfil, conteúdo e rastreio (R1-F1).
    with atomic(db):
        run, preview, tally = _publish_run_locked(db, company, run_id)
    db.refresh(run)
    out = _run_out(run)
    return KnowledgeOnboardingPublishOut(
        run=out,
        created=tally.created,
        updated=tally.updated,
        skipped=len(preview.skipped),
        target_ids=tally.target_ids,
        agent_behavior_pending=out.agent_behavior_pending,
    )


def _publish_run_locked(
    db: Session,
    company: Company,
    run_id: uuid.UUID,
) -> tuple[KnowledgeOnboardingRun, KnowledgeOnboardingPreviewOut, _PublishTally]:
    run = _get_onboarding_run(db, company, run_id, for_update=True)
    if run.status == KnowledgeOnboardingRunStatus.PUBLISHED:
        raise KnowledgeOnboardingConflictError("Este onboarding já foi publicado.")
    if run.status == KnowledgeOnboardingRunStatus.ARCHIVED:
        raise KnowledgeOnboardingConflictError("Este rascunho foi arquivado.")
    if (run.template_code, run.template_version) != (
        DEFAULT_TEMPLATE_CODE,
        DEFAULT_TEMPLATE_VERSION,
    ):
        raise KnowledgeOnboardingConflictError("Template desatualizado. Crie uma nova revisão.")

    # Runs da Company publicam na Base principal; rascunhos legados com Base
    # publicam na Base de origem, como antes.
    primary = ensure_primary_base(db, company)
    if run.knowledge_base_id is not None:
        target = _get_owned(db, company, run.knowledge_base_id, for_update=True)
        _require_active_base(target)
    else:
        target = primary

    preview = build_onboarding_preview(run.answers, _onboarding_template(run.template_code))
    run.generated_preview = preview.model_dump(mode="json")
    run.completion_score = preview.completion_score
    run.published_base_id = target.id
    db.add(run)
    db.flush()

    # O Perfil é da Company: vale mesmo quando a Base alvo não é a principal.
    company_profile.merge_profile(db, company, preview.company_profile)

    tally = _PublishTally()
    _publish_policies(db, company, run, preview, tally)
    _publish_faqs(db, company, run, preview, tally)
    _publish_catalog(db, company, run, preview, tally)

    run.status = KnowledgeOnboardingRunStatus.PUBLISHED
    run.published_at = datetime.now(UTC)
    db.add(run)
    return run, preview, tally


def index_structured_knowledge(
    db: Session, company: Company, knowledge_base_id: uuid.UUID
) -> KnowledgeStructuredIndexOut | KnowledgeStructuredIndexQueuedOut:
    """Pedido manual: enfileira com a reindexação automática, senão roda agora."""
    from app.core.config import get_settings
    from app.knowledge.structured_indexing import (
        index_structured_knowledge_base,
        request_reindex,
    )

    if get_settings().structured_index_auto_enabled:
        knowledge_base = _get_owned(db, company, knowledge_base_id, for_update=True)
        _require_active_base(knowledge_base)
        # Força a reconstrução: o job descarta versões já indexadas.
        knowledge_base.structured_index_version = None
        request_reindex(db, knowledge_base)
        db.commit()
        return KnowledgeStructuredIndexQueuedOut()
    result = index_structured_knowledge_base(db, company, knowledge_base_id)
    return KnowledgeStructuredIndexOut(
        indexed=result.indexed,
        deleted=result.deleted,
        skipped=result.skipped,
    )
