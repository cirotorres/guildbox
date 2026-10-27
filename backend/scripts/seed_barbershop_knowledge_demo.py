"""Carga idempotente de conhecimento demo para uma barbearia fictícia.

Uso no backend:
    python scripts/seed_barbershop_knowledge_demo.py --email ciro@ciro.com

Por segurança, o script não cria usuário nem escolhe a primeira Company do
banco. Ele só atua quando encontra exatamente o e-mail solicitado.
"""

import argparse
from datetime import time
from decimal import Decimal

from sqlalchemy import func, select

from app.agents.models import Agent
from app.channels import models as _channel_models  # noqa: F401
from app.companies.models import Company, User
from app.companies.profile import merge_profile
from app.core.database import SessionLocal
from app.knowledge.models import (
    AvailabilityStatus,
    CatalogItem,
    CustomerPolicy,
    FrequentlyAskedQuestion,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    PolicyCategory,
    PriceMode,
    ProductDetails,
    ServiceDetails,
    agent_knowledge_bases,
)
from app.scheduling.models import AvailabilityRule, Professional, ProfessionalService

DEFAULT_BASE_NAME = "Barbearia Vintage Demo"

# Fatos da Barbearia Vintage: vão para o Perfil da Empresa (spec 0003).
PROFILE = {
    "public_name": "Barbearia Vintage",
    "segment": "barbearia",
    "short_description": (
        "Barbearia fictícia especializada em cuidados masculinos, com atendimento "
        "cordial, objetivo e focado em ajudar o cliente a escolher o serviço ideal."
    ),
    "main_offers": [
        "Corte masculino",
        "Barba",
        "Cabelo infantil",
        "Tratamentos capilares",
        "Produtos de finalização",
    ],
    "address": "Rua das Acácias, 128, bairro Aldeota, Fortaleza-CE",
    "reference_point": "Em frente à Praça do Relógio",
    "service_hours": (
        "Segunda a sexta das 08h às 19h e sábados das 08h às 14h. Não abrimos aos domingos."
    ),
    "payment_methods": ["PIX", "Dinheiro", "Cartão de débito", "Cartão de crédito"],
    "parking_or_access": (
        "Duas vagas rotativas na frente da loja e convênio com estacionamento na rua "
        "lateral, com desconto de 30% para clientes."
    ),
}

# Políticas dizíveis ao cliente, a partir dos fatos já presentes nas FAQs.
POLICIES = (
    {
        "title": "Atrasos",
        "content": (
            "Há tolerância de 10 minutos. Após esse período, o atendimento pode virar "
            "encaixe ou precisar ser reagendado."
        ),
        "category": PolicyCategory.DELAY,
        "priority": 10,
    },
    {
        "title": "Parcelamento",
        "content": "Parcelamento somente para compras acima de R$ 150,00.",
        "category": PolicyCategory.PAYMENT,
        "priority": 20,
    },
    {
        "title": "Atendimento infantil",
        "content": (
            "Atendemos crianças a partir de 4 anos. Para crianças menores, recomendamos "
            "falar com atendimento humano antes de agendar."
        ),
        "category": PolicyCategory.OTHER,
        "priority": 30,
    },
)

# Regras antigas do demo eram instruções internas, não políticas: tom e limites
# agora são do Agent e o escopo é do Perfil.
LEGACY_INSTRUCTION_TITLES = ("Tom de atendimento", "Escopo de respostas", "Política de agenda")

FAQS = (
    {
        "question": "Quem é a Barbearia Vintage?",
        "answer": (
            "A Barbearia Vintage é uma barbearia fictícia especializada em cuidados "
            "masculinos. Atendemos corte masculino, barba, cabelo infantil, tratamentos "
            "capilares e venda de produtos de finalização. Nosso atendimento é cordial, "
            "objetivo e focado em ajudar o cliente a escolher o serviço ideal com "
            "segurança."
        ),
    },
    {
        "question": "O que a Barbearia Vintage oferece?",
        "answer": (
            "Oferecemos serviços de corte masculino, barba completa, combo corte e "
            "barba, corte infantil, hidratação capilar e produtos como pomadas, balm "
            "pós-barba, óleo para barba e shampoo. Quando o cliente quiser agendar, "
            "consultamos a disponibilidade real antes de confirmar."
        ),
    },
    {
        "question": "Qual é o endereço da barbearia?",
        "answer": (
            "A Barbearia Vintage fica na Rua das Acácias, 128, bairro Aldeota, "
            "Fortaleza-CE. O ponto de referência é em frente à Praça do Relógio."
        ),
    },
    {
        "question": "Qual é o horário de atendimento?",
        "answer": (
            "Atendemos de segunda a sexta das 08h às 19h e aos sábados das 08h às 14h. "
            "Não abrimos aos domingos."
        ),
    },
    {
        "question": "Quais formas de pagamento são aceitas?",
        "answer": (
            "Aceitamos PIX, dinheiro, cartão de débito e cartão de crédito. "
            "Parcelamento somente para compras acima de R$ 150,00."
        ),
    },
    {
        "question": "A barbearia atende por ordem de chegada?",
        "answer": (
            "Atendemos preferencialmente com horário agendado. Encaixes podem ocorrer, "
            "mas dependem da disponibilidade do dia."
        ),
    },
    {
        "question": "Qual é a política de atraso?",
        "answer": (
            "Há tolerância de 10 minutos. Após esse período, o atendimento pode virar "
            "encaixe ou precisar ser reagendado."
        ),
    },
    {
        "question": "Crianças podem ser atendidas?",
        "answer": (
            "Sim. Atendemos crianças a partir de 4 anos. Para crianças menores, "
            "recomendamos falar com atendimento humano antes de agendar."
        ),
    },
    {
        "question": "Existe estacionamento?",
        "answer": (
            "Temos duas vagas rotativas na frente da loja e convênio com estacionamento "
            "na Rua lateral, com desconto de 30% para clientes."
        ),
    },
    {
        "question": "Posso levar meu próprio produto?",
        "answer": (
            "Pode sim. O barbeiro avalia o produto antes do uso para evitar irritações "
            "ou resultado diferente do esperado."
        ),
    },
)

SERVICES = (
    {
        "name": "Corte clássico",
        "description": "Corte masculino com tesoura e máquina, finalização inclusa.",
        "category": "Cabelo",
        "price_amount": Decimal("45.00"),
        "duration_minutes": 45,
        "notes": "Indicado para estilos sociais, degradê leve e manutenção mensal.",
    },
    {
        "name": "Degradê navalhado",
        "description": "Corte com transição marcada e acabamento na navalha.",
        "category": "Cabelo",
        "price_amount": Decimal("55.00"),
        "duration_minutes": 60,
        "notes": "Recomendado para quem busca acabamento mais detalhado.",
    },
    {
        "name": "Barba completa",
        "description": "Modelagem, toalha quente, navalha e balm pós-barba.",
        "category": "Barba",
        "price_amount": Decimal("40.00"),
        "duration_minutes": 35,
        "notes": "Pode ser combinada com corte em combo.",
    },
    {
        "name": "Combo corte e barba",
        "description": "Corte masculino e barba completa no mesmo atendimento.",
        "category": "Combo",
        "price_amount": Decimal("80.00"),
        "duration_minutes": 80,
        "notes": "Economia de R$ 5,00 em relação aos serviços separados.",
    },
    {
        "name": "Corte infantil",
        "description": "Corte para crianças a partir de 4 anos.",
        "category": "Infantil",
        "price_amount": Decimal("38.00"),
        "duration_minutes": 40,
        "notes": "Responsável deve permanecer na barbearia durante o atendimento.",
    },
    {
        "name": "Hidratação capilar",
        "description": "Tratamento rápido para fios ressecados com finalização.",
        "category": "Tratamento",
        "price_amount": Decimal("65.00"),
        "duration_minutes": 50,
        "notes": (
            "Não substitui avaliação dermatológica em caso de irritação no "
            "couro cabeludo."
        ),
    },
)

SERVICE_PROFESSIONALS = {
    "Corte clássico": ("Ana", "Rafael"),
    "Degradê navalhado": ("Rafael",),
    "Barba completa": ("Ana", "Rafael"),
    "Combo corte e barba": ("Ana", "Rafael"),
    "Corte infantil": ("Ana",),
    "Hidratação capilar": ("Rafael",),
}

PRODUCTS = (
    {
        "name": "Pomada Matte Vintage",
        "description": "Pomada modeladora com efeito seco e fixação média.",
        "category": "Finalização",
        "price_amount": Decimal("49.90"),
        "sku": "PV-MATTE-80",
        "unit": "80g",
        "notes": "Indicada para cabelo curto e médio. Aroma amadeirado.",
    },
    {
        "name": "Balm Pós-Barba Calm",
        "description": "Balm hidratante para reduzir ardor após a barba.",
        "category": "Barba",
        "price_amount": Decimal("39.90"),
        "sku": "BB-CALM-120",
        "unit": "120ml",
        "notes": "Sem álcool. Recomendado para pele sensível.",
    },
    {
        "name": "Óleo para Barba Lenhador",
        "description": "Óleo para hidratar barba média ou longa.",
        "category": "Barba",
        "price_amount": Decimal("59.90"),
        "sku": "OB-LENH-30",
        "unit": "30ml",
        "notes": "Usar de 3 a 5 gotas após o banho.",
    },
    {
        "name": "Shampoo Antiqueda Fortify",
        "description": "Shampoo auxiliar para fortalecimento dos fios.",
        "category": "Cabelo",
        "price_amount": Decimal("64.90"),
        "sku": "SH-FORT-250",
        "unit": "250ml",
        "notes": "Produto cosmético; não substitui orientação médica.",
    },
)


def _get_or_create_base(db, company_id, base_name: str) -> KnowledgeBase:
    base = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company_id,
            func.lower(KnowledgeBase.name) == base_name.lower(),
        )
    )
    if base is None:
        base = KnowledgeBase(
            company_id=company_id,
            name=base_name,
            description=(
                "Base fictícia da Barbearia Vintage para testar respostas, busca "
                "estruturada, documentos e embeddings."
            ),
            status=KnowledgeBaseStatus.ACTIVE,
        )
        db.add(base)
        db.flush()
    return base


def _touch_base(base: KnowledgeBase, changed: bool) -> None:
    if changed:
        base.content_version += 1


def _upsert_policy(db, company_id, base: KnowledgeBase, definition: dict) -> bool:
    row = db.execute(
        select(Knowledge, CustomerPolicy)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.kind == KnowledgeKind.POLICY,
            func.lower(CustomerPolicy.title) == definition["title"].lower(),
        )
    ).first()
    if row is None:
        item = Knowledge(
            company_id=company_id,
            knowledge_base_id=base.id,
            kind=KnowledgeKind.POLICY,
            status=KnowledgeStatus.ACTIVE,
        )
        db.add(item)
        db.flush()
        db.add(
            CustomerPolicy(
                knowledge_id=item.id,
                title=definition["title"],
                content=definition["content"],
                category=definition["category"],
                priority=definition["priority"],
            )
        )
        return True

    item, policy = row
    changed = False
    if item.status != KnowledgeStatus.ACTIVE:
        item.status = KnowledgeStatus.ACTIVE
        changed = True
    for field in ("title", "content", "category", "priority"):
        if getattr(policy, field) != definition[field]:
            setattr(policy, field, definition[field])
            changed = True
    return changed


def _archive_legacy_instruction_policies(db, company_id, base: KnowledgeBase) -> bool:
    items = db.scalars(
        select(Knowledge)
        .join(CustomerPolicy, CustomerPolicy.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.kind == KnowledgeKind.POLICY,
            Knowledge.status == KnowledgeStatus.ACTIVE,
            CustomerPolicy.title.in_(LEGACY_INSTRUCTION_TITLES),
        )
    ).all()
    for item in items:
        item.status = KnowledgeStatus.ARCHIVED
    return bool(items)


def _ensure_primary(db, company_id, base: KnowledgeBase) -> None:
    has_primary = db.scalar(
        select(KnowledgeBase.id).where(
            KnowledgeBase.company_id == company_id,
            KnowledgeBase.is_primary.is_(True),
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
    )
    if has_primary is None:
        db.execute(
            KnowledgeBase.__table__.update()
            .where(KnowledgeBase.company_id == company_id, KnowledgeBase.is_primary.is_(True))
            .values(is_primary=False)
        )
        base.is_primary = True


def _upsert_faq(db, company_id, base: KnowledgeBase, definition: dict) -> bool:
    row = db.execute(
        select(Knowledge, FrequentlyAskedQuestion)
        .join(FrequentlyAskedQuestion, FrequentlyAskedQuestion.knowledge_id == Knowledge.id)
        .where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.kind == KnowledgeKind.FAQ,
            func.lower(FrequentlyAskedQuestion.question) == definition["question"].lower(),
        )
    ).first()
    if row is None:
        item = Knowledge(
            company_id=company_id,
            knowledge_base_id=base.id,
            kind=KnowledgeKind.FAQ,
            status=KnowledgeStatus.ACTIVE,
        )
        db.add(item)
        db.flush()
        db.add(
            FrequentlyAskedQuestion(
                knowledge_id=item.id,
                question=definition["question"],
                answer=definition["answer"],
            )
        )
        return True

    item, faq = row
    changed = False
    if item.status != KnowledgeStatus.ACTIVE:
        item.status = KnowledgeStatus.ACTIVE
        changed = True
    for field in ("question", "answer"):
        if getattr(faq, field) != definition[field]:
            setattr(faq, field, definition[field])
            changed = True
    return changed


def _upsert_catalog_item(
    db,
    company_id,
    base: KnowledgeBase,
    definition: dict,
    *,
    kind: KnowledgeKind,
) -> bool:
    item = db.scalar(
        select(Knowledge).where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == base.id,
            Knowledge.kind == kind,
            func.lower(Knowledge.name) == definition["name"].lower(),
        )
    )
    changed = False
    if item is None:
        item = Knowledge(
            company_id=company_id,
            knowledge_base_id=base.id,
            name=definition["name"],
            kind=kind,
            status=KnowledgeStatus.ACTIVE,
        )
        db.add(item)
        db.flush()
        db.add(
            CatalogItem(
                knowledge_id=item.id,
                description=definition["description"],
                category=definition["category"],
                price_mode=PriceMode.FIXED,
                price_amount=definition["price_amount"],
                currency="BRL",
                availability=AvailabilityStatus.AVAILABLE,
                notes=definition["notes"],
            )
        )
        if kind == KnowledgeKind.SERVICE:
            db.add(
                ServiceDetails(
                    knowledge_id=item.id,
                    duration_minutes=definition["duration_minutes"],
                    requires_scheduling=True,
                )
            )
        else:
            db.add(
                ProductDetails(
                    knowledge_id=item.id,
                    sku=definition["sku"],
                    unit=definition["unit"],
                )
            )
        return True

    if item.status != KnowledgeStatus.ACTIVE:
        item.status = KnowledgeStatus.ACTIVE
        changed = True

    catalog = db.get(CatalogItem, item.id)
    catalog_fields = {
        "description": definition["description"],
        "category": definition["category"],
        "price_mode": PriceMode.FIXED,
        "price_amount": definition["price_amount"],
        "currency": "BRL",
        "availability": AvailabilityStatus.AVAILABLE,
        "notes": definition["notes"],
    }
    for field, value in catalog_fields.items():
        if getattr(catalog, field) != value:
            setattr(catalog, field, value)
            changed = True

    if kind == KnowledgeKind.SERVICE:
        details = db.get(ServiceDetails, item.id)
        if details.duration_minutes != definition["duration_minutes"]:
            details.duration_minutes = definition["duration_minutes"]
            changed = True
        if details.requires_scheduling is not True:
            details.requires_scheduling = True
            changed = True
    else:
        details = db.get(ProductDetails, item.id)
        for field in ("sku", "unit"):
            if getattr(details, field) != definition[field]:
                setattr(details, field, definition[field])
                changed = True

    return changed


def _link_agents(db, company_id, base: KnowledgeBase) -> int:
    linked = 0
    agents = list(db.scalars(select(Agent).where(Agent.company_id == company_id)))
    for agent in agents:
        association = db.execute(
            select(agent_knowledge_bases).where(
                agent_knowledge_bases.c.agent_id == agent.id,
                agent_knowledge_bases.c.knowledge_base_id == base.id,
            )
        ).first()
        if association is None:
            db.execute(
                agent_knowledge_bases.insert().values(
                    agent_id=agent.id,
                    knowledge_base_id=base.id,
                    company_id=company_id,
                )
            )
            agent.config_version += 1
            linked += 1
    return linked


def _get_or_create_professional(db, company_id, name: str) -> Professional:
    professional = db.scalar(
        select(Professional).where(
            Professional.company_id == company_id,
            func.lower(Professional.name) == name.lower(),
        )
    )
    if professional is None:
        professional = Professional(
            company_id=company_id,
            name=name,
            timezone="America/Fortaleza",
            active=True,
        )
        db.add(professional)
        db.flush()
    elif not professional.active:
        professional.active = True
    return professional


def _ensure_weekly_schedule(db, company_id, professional: Professional) -> int:
    created = 0
    for weekday in range(5):
        for start, end in ((time(8), time(12)), (time(13), time(18))):
            exists = db.scalar(
                select(AvailabilityRule.id).where(
                    AvailabilityRule.company_id == company_id,
                    AvailabilityRule.professional_id == professional.id,
                    AvailabilityRule.weekday == weekday,
                    AvailabilityRule.start_time == start,
                    AvailabilityRule.end_time == end,
                )
            )
            if exists is None:
                db.add(
                    AvailabilityRule(
                        company_id=company_id,
                        professional_id=professional.id,
                        weekday=weekday,
                        start_time=start,
                        end_time=end,
                    )
                )
                created += 1
    return created


def _link_demo_schedule(db, company_id, base: KnowledgeBase) -> int:
    """Cria vínculos operacionais mínimos para testar a agenda da barbearia."""
    changed = 0
    professionals = {
        name: _get_or_create_professional(db, company_id, name)
        for name in ("Ana", "Rafael")
    }
    for professional in professionals.values():
        changed += _ensure_weekly_schedule(db, company_id, professional)

    services = {
        knowledge.name: knowledge
        for knowledge in db.scalars(
            select(Knowledge).where(
                Knowledge.company_id == company_id,
                Knowledge.knowledge_base_id == base.id,
                Knowledge.kind == KnowledgeKind.SERVICE,
                Knowledge.status == KnowledgeStatus.ACTIVE,
            )
        )
        if knowledge.name
    }
    for service_name, professional_names in SERVICE_PROFESSIONALS.items():
        service = services.get(service_name)
        if service is None:
            continue
        for professional_name in professional_names:
            professional = professionals[professional_name]
            link = db.scalar(
                select(ProfessionalService).where(
                    ProfessionalService.company_id == company_id,
                    ProfessionalService.professional_id == professional.id,
                    ProfessionalService.service_id == service.id,
                )
            )
            if link is None:
                db.add(
                    ProfessionalService(
                        company_id=company_id,
                        professional_id=professional.id,
                        service_id=service.id,
                    )
                )
                changed += 1
    return changed


def seed(email: str, base_name: str, *, link_agents: bool) -> dict[str, int | str]:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            raise RuntimeError(
                f"Usuário {email!r} não encontrado; nenhuma informação foi alterada."
            )

        base = _get_or_create_base(db, user.company_id, base_name)
        _ensure_primary(db, user.company_id, base)
        changed = int(_archive_legacy_instruction_policies(db, user.company_id, base))
        for definition in POLICIES:
            changed += int(_upsert_policy(db, user.company_id, base, definition))
        for definition in FAQS:
            changed += int(_upsert_faq(db, user.company_id, base, definition))
        for definition in SERVICES:
            changed += int(
                _upsert_catalog_item(
                    db,
                    user.company_id,
                    base,
                    definition,
                    kind=KnowledgeKind.SERVICE,
                )
            )
        for definition in PRODUCTS:
            changed += int(
                _upsert_catalog_item(
                    db,
                    user.company_id,
                    base,
                    definition,
                    kind=KnowledgeKind.PRODUCT,
                )
            )

        _touch_base(base, changed > 0)
        linked = _link_agents(db, user.company_id, base) if link_agents else 0
        schedule_links = _link_demo_schedule(db, user.company_id, base)
        db.commit()
        company = db.get(Company, user.company_id)
        profile_version = merge_profile(db, company, PROFILE).content_version
        return {
            "email": user.email,
            "company_id": str(user.company_id),
            "knowledge_base_id": str(base.id),
            "knowledge_base_name": base.name,
            "changed_items": changed,
            "policies": len(POLICIES),
            "profile_version": profile_version,
            "faqs": len(FAQS),
            "services": len(SERVICES),
            "products": len(PRODUCTS),
            "agents_linked": linked,
            "schedule_links": schedule_links,
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="ciro@ciro.com")
    parser.add_argument("--base-name", default=DEFAULT_BASE_NAME)
    parser.add_argument(
        "--no-link-agents",
        action="store_true",
        help="Não associa automaticamente a base aos Agents da Company.",
    )
    args = parser.parse_args()
    result = seed(args.email, args.base_name, link_agents=not args.no_link_agents)
    print(
        "Conhecimento demo pronto: "
        f"base '{result['knowledge_base_name']}', "
        f"perfil na versão {result['profile_version']}, "
        f"{result['policies']} políticas, {result['faqs']} FAQs, "
        f"{result['services']} serviços, {result['products']} produtos, "
        f"{result['agents_linked']} agentes associados, "
        f"{result['schedule_links']} vínculos de agenda, "
        f"{result['changed_items']} itens criados/atualizados."
    )


if __name__ == "__main__":
    main()
