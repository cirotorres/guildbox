"""Carga idempotente da agenda demo na empresa do usuário informado.

Uso no backend:
    python scripts/seed_scheduling_demo.py

Por segurança, o script não cria usuário nem escolhe a primeira Company do
banco. Ele só atua quando encontra exatamente o e-mail solicitado.
"""

import argparse
from datetime import time
from decimal import Decimal

from sqlalchemy import func, select

from app.agents.models import Agent
from app.companies.models import User
from app.core.database import SessionLocal
from app.knowledge.models import (
    AvailabilityStatus,
    CatalogItem,
    Knowledge,
    KnowledgeBase,
    KnowledgeBaseStatus,
    KnowledgeKind,
    KnowledgeStatus,
    PriceMode,
    ServiceDetails,
    agent_knowledge_bases,
)
from app.scheduling.models import (
    AvailabilityRule,
    Professional,
    ProfessionalService,
)

DEMO_BASE_NAME = "Agenda Demo GuildBox"
DEMO_SERVICES = (
    {
        "name": "Corte de cabelo",
        "description": "Corte personalizado com avaliação inicial.",
        "category": "Beleza",
        "price": Decimal("45.00"),
        "duration": 45,
        "professionals": ("Ana", "Rafael"),
    },
    {
        "name": "Barba completa",
        "description": "Modelagem e acabamento de barba.",
        "category": "Beleza",
        "price": Decimal("35.00"),
        "duration": 30,
        "professionals": ("Rafael",),
    },
    {
        "name": "Consultoria de imagem",
        "description": "Orientação individual de estilo e imagem.",
        "category": "Consultoria",
        "price": Decimal("150.00"),
        "duration": 60,
        "professionals": ("Ana",),
    },
)


def _get_or_create_base(db, company_id):
    knowledge_base = db.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.company_id == company_id,
            func.lower(KnowledgeBase.name) == DEMO_BASE_NAME.lower(),
        )
    )
    if knowledge_base is None:
        knowledge_base = KnowledgeBase(
            company_id=company_id,
            name=DEMO_BASE_NAME,
            description=(
                "Dados controlados para validar a pipeline interna de agendamentos."
            ),
            status=KnowledgeBaseStatus.ACTIVE,
        )
        db.add(knowledge_base)
        db.flush()
    return knowledge_base


def _get_or_create_service(db, company_id, knowledge_base, definition):
    knowledge = db.scalar(
        select(Knowledge).where(
            Knowledge.company_id == company_id,
            Knowledge.knowledge_base_id == knowledge_base.id,
            Knowledge.kind == KnowledgeKind.SERVICE,
            func.lower(Knowledge.name) == definition["name"].lower(),
        )
    )
    if knowledge is None:
        knowledge = Knowledge(
            company_id=company_id,
            knowledge_base_id=knowledge_base.id,
            name=definition["name"],
            kind=KnowledgeKind.SERVICE,
            status=KnowledgeStatus.ACTIVE,
        )
        db.add(knowledge)
        db.flush()
        db.add(
            CatalogItem(
                knowledge_id=knowledge.id,
                description=definition["description"],
                category=definition["category"],
                price_mode=PriceMode.FIXED,
                price_amount=definition["price"],
                currency="BRL",
                availability=AvailabilityStatus.AVAILABLE,
                notes="Serviço de demonstração da agenda GuildBox.",
            )
        )
        db.add(
            ServiceDetails(
                knowledge_id=knowledge.id,
                duration_minutes=definition["duration"],
                requires_scheduling=True,
            )
        )
        knowledge_base.content_version += 1
        db.flush()
    return knowledge


def _get_or_create_professional(db, company_id, name):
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
    return professional


def _ensure_weekly_schedule(db, company_id, professional):
    for weekday in range(5):
        for start, end in ((time(8), time(12)), (time(13), time(18))):
            exists = db.scalar(
                select(AvailabilityRule.id).where(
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


def seed(email: str) -> dict[str, int | str]:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            raise RuntimeError(
                f"Usuário {email!r} não encontrado; nenhuma informação foi alterada."
            )

        knowledge_base = _get_or_create_base(db, user.company_id)
        professionals = {
            name: _get_or_create_professional(db, user.company_id, name)
            for name in ("Ana", "Rafael")
        }
        for professional in professionals.values():
            _ensure_weekly_schedule(db, user.company_id, professional)

        services = []
        for definition in DEMO_SERVICES:
            service = _get_or_create_service(
                db, user.company_id, knowledge_base, definition
            )
            services.append(service)
            for professional_name in definition["professionals"]:
                professional = professionals[professional_name]
                link = db.scalar(
                    select(ProfessionalService).where(
                        ProfessionalService.professional_id == professional.id,
                        ProfessionalService.service_id == service.id,
                    )
                )
                if link is None:
                    db.add(
                        ProfessionalService(
                            company_id=user.company_id,
                            professional_id=professional.id,
                            service_id=service.id,
                        )
                    )

        agents = list(
            db.scalars(select(Agent).where(Agent.company_id == user.company_id))
        )
        for agent in agents:
            association = db.execute(
                select(agent_knowledge_bases).where(
                    agent_knowledge_bases.c.agent_id == agent.id,
                    agent_knowledge_bases.c.knowledge_base_id == knowledge_base.id,
                )
            ).first()
            if association is None:
                db.execute(
                    agent_knowledge_bases.insert().values(
                        agent_id=agent.id,
                        knowledge_base_id=knowledge_base.id,
                        company_id=user.company_id,
                    )
                )
                agent.config_version += 1

        db.commit()
        return {
            "email": user.email,
            "company_id": str(user.company_id),
            "knowledge_base_id": str(knowledge_base.id),
            "services": len(services),
            "professionals": len(professionals),
            "agents_linked": len(agents),
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="ciro@ciro.com")
    args = parser.parse_args()
    result = seed(args.email)
    print(
        "Agenda demo pronta: "
        f"{result['services']} serviços, {result['professionals']} profissionais, "
        f"{result['agents_linked']} agentes associados em {result['email']}."
    )


if __name__ == "__main__":
    main()
