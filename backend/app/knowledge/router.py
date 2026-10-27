"""Gestão das Bases de Conhecimento da Company (BR-045..048)."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentCompany, CurrentOwner, CurrentUser, DbSession
from app.knowledge import service
from app.knowledge.schemas import (
    FAQCreate,
    FAQOut,
    FAQUpdate,
    KnowledgeBaseCreate,
    KnowledgeBaseOut,
    KnowledgeBaseUpdate,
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

router = APIRouter()


@router.get(
    "/onboarding-templates",
    response_model=list[KnowledgeOnboardingTemplateDefinitionOut],
)
def list_knowledge_onboarding_templates(
    _user: CurrentUser,
) -> list[KnowledgeOnboardingTemplateDefinitionOut]:
    return service.list_templates()


@router.get(
    "/onboarding-templates/{template_code}",
    response_model=KnowledgeOnboardingTemplateDefinitionOut,
)
def get_knowledge_onboarding_template(
    template_code: str,
    _user: CurrentUser,
) -> KnowledgeOnboardingTemplateDefinitionOut:
    return service.get_template(template_code)


@router.post(
    "/bases", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED
)
def create_knowledge_base(
    data: KnowledgeBaseCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(service.create(db, company, data))


@router.post("/bases/primary", response_model=KnowledgeBaseOut)
def ensure_primary_knowledge_base(
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeBaseOut:
    """Devolve a Base principal, criando "Conhecimento principal" se faltar."""
    return KnowledgeBaseOut.model_validate(service.ensure_primary_base(db, company))


@router.get("/bases", response_model=list[KnowledgeBaseOut])
def list_knowledge_bases(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[KnowledgeBaseOut]:
    bases = service.list_bases(db, company, include_archived=include_archived)
    return [KnowledgeBaseOut.model_validate(item) for item in bases]


@router.get("/bases/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def get_knowledge_base(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(
        service.get(db, company, knowledge_base_id)
    )


@router.patch("/bases/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def update_knowledge_base(
    knowledge_base_id: uuid.UUID,
    data: KnowledgeBaseUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(
        service.update(db, company, knowledge_base_id, data)
    )


@router.post(
    "/onboarding-runs",
    response_model=KnowledgeOnboardingRunOut,
    status_code=status.HTTP_201_CREATED,
)
def create_knowledge_onboarding_run(
    data: KnowledgeOnboardingRunCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeOnboardingRunOut:
    return service.create_onboarding_run(db, company, data)


@router.get("/onboarding-runs", response_model=list[KnowledgeOnboardingRunOut])
def list_knowledge_onboarding_runs(
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> list[KnowledgeOnboardingRunOut]:
    return service.list_onboarding_runs(db, company)


@router.get("/onboarding-runs/{run_id}", response_model=KnowledgeOnboardingRunOut)
def get_knowledge_onboarding_run(
    run_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> KnowledgeOnboardingRunOut:
    return service.get_onboarding_run(db, company, run_id)


@router.patch("/onboarding-runs/{run_id}", response_model=KnowledgeOnboardingRunOut)
def update_knowledge_onboarding_run(
    run_id: uuid.UUID,
    data: KnowledgeOnboardingRunUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeOnboardingRunOut:
    return service.update_onboarding_run(db, company, run_id, data)


@router.post(
    "/onboarding-runs/{run_id}/preview",
    response_model=KnowledgeOnboardingPreviewOut,
)
def preview_knowledge_onboarding_run(
    run_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeOnboardingPreviewOut:
    return service.preview_onboarding_run(db, company, run_id)


@router.post(
    "/onboarding-runs/{run_id}/revisions",
    response_model=KnowledgeOnboardingRunOut,
    status_code=status.HTTP_201_CREATED,
)
def create_knowledge_onboarding_revision(
    run_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeOnboardingRunOut:
    return service.create_onboarding_revision(db, company, run_id)


@router.post(
    "/onboarding-runs/{run_id}/publish",
    response_model=KnowledgeOnboardingPublishOut,
)
def publish_knowledge_onboarding_run(
    run_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeOnboardingPublishOut:
    return service.publish_onboarding_run(db, company, run_id)


@router.post(
    "/bases/{knowledge_base_id}/structured-index",
    response_model=KnowledgeStructuredIndexOut | KnowledgeStructuredIndexQueuedOut,
)
def index_structured_knowledge_base(
    knowledge_base_id: uuid.UUID,
    response: Response,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> KnowledgeStructuredIndexOut | KnowledgeStructuredIndexQueuedOut:
    """202 com a reindexação automática (enfileira); 200 síncrono sem ela."""
    result = service.index_structured_knowledge(db, company, knowledge_base_id)
    if isinstance(result, KnowledgeStructuredIndexQueuedOut):
        response.status_code = status.HTTP_202_ACCEPTED
    return result


@router.post(
    "/bases/{knowledge_base_id}/policies",
    response_model=PolicyOut,
    status_code=status.HTTP_201_CREATED,
)
def create_policy(
    knowledge_base_id: uuid.UUID,
    data: PolicyCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> PolicyOut:
    return service.create_policy(db, company, knowledge_base_id, data)


@router.get("/bases/{knowledge_base_id}/policies", response_model=list[PolicyOut])
def list_policies(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[PolicyOut]:
    return service.list_policies(
        db,
        company,
        knowledge_base_id,
        include_archived=include_archived,
    )


@router.get("/policies/{knowledge_id}", response_model=PolicyOut)
def get_policy(
    knowledge_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> PolicyOut:
    return service.get_policy(db, company, knowledge_id)


@router.patch("/policies/{knowledge_id}", response_model=PolicyOut)
def update_policy(
    knowledge_id: uuid.UUID,
    data: PolicyUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> PolicyOut:
    return service.update_policy(db, company, knowledge_id, data)


@router.post(
    "/bases/{knowledge_base_id}/faqs",
    response_model=FAQOut,
    status_code=status.HTTP_201_CREATED,
)
def create_faq(
    knowledge_base_id: uuid.UUID,
    data: FAQCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> FAQOut:
    return service.create_faq(db, company, knowledge_base_id, data)


@router.get("/bases/{knowledge_base_id}/faqs", response_model=list[FAQOut])
def list_faqs(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[FAQOut]:
    return service.list_faqs(
        db,
        company,
        knowledge_base_id,
        include_archived=include_archived,
    )


@router.get("/faqs/{knowledge_id}", response_model=FAQOut)
def get_faq(
    knowledge_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> FAQOut:
    return service.get_faq(db, company, knowledge_id)


@router.patch("/faqs/{knowledge_id}", response_model=FAQOut)
def update_faq(
    knowledge_id: uuid.UUID,
    data: FAQUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> FAQOut:
    return service.update_faq(db, company, knowledge_id, data)


@router.post(
    "/bases/{knowledge_base_id}/products",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    knowledge_base_id: uuid.UUID,
    data: ProductCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProductOut:
    return service.create_product(db, company, knowledge_base_id, data)


@router.get(
    "/bases/{knowledge_base_id}/products", response_model=list[ProductOut]
)
def list_products(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[ProductOut]:
    return service.list_products(
        db,
        company,
        knowledge_base_id,
        include_archived=include_archived,
    )


@router.get("/products/{knowledge_id}", response_model=ProductOut)
def get_product(
    knowledge_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> ProductOut:
    return service.get_product(db, company, knowledge_id)


@router.patch("/products/{knowledge_id}", response_model=ProductOut)
def update_product(
    knowledge_id: uuid.UUID,
    data: ProductUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ProductOut:
    return service.update_product(db, company, knowledge_id, data)


@router.post(
    "/bases/{knowledge_base_id}/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_service(
    knowledge_base_id: uuid.UUID,
    data: ServiceCreate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ServiceOut:
    return service.create_service(db, company, knowledge_base_id, data)


@router.get(
    "/bases/{knowledge_base_id}/services", response_model=list[ServiceOut]
)
def list_services(
    knowledge_base_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
    include_archived: bool = False,
) -> list[ServiceOut]:
    return service.list_services(
        db,
        company,
        knowledge_base_id,
        include_archived=include_archived,
    )


@router.get("/services/{knowledge_id}", response_model=ServiceOut)
def get_service(
    knowledge_id: uuid.UUID,
    db: DbSession,
    company: CurrentCompany,
    _user: CurrentUser,
) -> ServiceOut:
    return service.get_service(db, company, knowledge_id)


@router.patch("/services/{knowledge_id}", response_model=ServiceOut)
def update_service(
    knowledge_id: uuid.UUID,
    data: ServiceUpdate,
    db: DbSession,
    company: CurrentCompany,
    _owner: CurrentOwner,
) -> ServiceOut:
    return service.update_service(db, company, knowledge_id, data)
