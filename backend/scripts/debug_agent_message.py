"""Depura uma mensagem sem persistir resposta, enviar por canal ou chamar o modelo.

Uso no container:
    python /app/scripts/debug_agent_message.py --email ciro@ciro.com --message "Legal"
    python /app/scripts/debug_agent_message.py --message "e o mais barato?" --planner

Com AGENT_ROUTER=llm (ou --planner) imprime a decisão do planner, que é a única
chamada de modelo do script; o modelo principal nunca é chamado.
"""

import argparse

from sqlalchemy import func, select

from app.agent_runtime import planner
from app.agent_runtime.intent_classifier import classify_intent_decision
from app.agent_runtime.intents import detect_intent
from app.agents.models import Agent
from app.ai import context_builder, instant_responses, retrieval
from app.companies.models import CompanyProfile, User
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.knowledge import catalog_lookup
from app.knowledge.pricing import format_price
from app.scheduling import policy as scheduling_policy


def debug(email: str, message: str, agent_name: str | None, use_planner: bool = False) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            raise RuntimeError(f"Usuário {email!r} não encontrado.")

        stmt = select(Agent).where(Agent.company_id == user.company_id)
        if agent_name:
            stmt = stmt.where(func.lower(Agent.name) == agent_name.lower())
        agent = db.scalar(stmt.order_by(Agent.created_at.desc()))
        if agent is None:
            raise RuntimeError("Nenhum Agent encontrado para essa Company.")

        settings = get_settings()
        company = user.company
        decision = classify_intent_decision(message)
        instant = instant_responses.answer_if_instant(agent, message)
        try:
            found = retrieval.search_knowledge(
                db, company, agent, message, limit=settings.ai_structured_max_items
            )
            sources, warnings = found.sources, found.warnings
        except retrieval.RetrievalUnavailableError:
            sources, warnings = [], ["retrieval_unavailable"]
        catalog_query = catalog_lookup.query_from_message(
            message, catalog_terms=catalog_lookup.catalog_terms(db, company, agent)
        )
        catalog_items = (
            catalog_lookup.lookup(db, company, agent, catalog_query) if catalog_query else []
        )
        profile = db.get(CompanyProfile, company.id)
        built = context_builder.build_agent_messages(
            agent,
            profile,
            message,
            sources,
            [],
            budgets=context_builder.ContextBudgets.from_total(
                settings.ai_context_max_characters
            ),
            company_name=company.name,
            catalog_items=catalog_items,
        )

        print(f"Company: {user.company_id}")
        print(f"Agent: {agent.name} ({agent.id})")
        print(f"Mensagem: {message}")
        print()
        print("Intenção")
        print(f"- determinística: {detect_intent(message)}")
        print(
            "- decisão final: "
            f"{decision.intent} via {decision.source} "
            f"(score={decision.score:.3f}, margin={decision.margin:.3f})"
        )
        for candidate in decision.candidates:
            margin = "" if candidate.margin is None else f", margin={candidate.margin:.3f}"
            raw = (
                ""
                if candidate.raw_score is None
                else f" raw={candidate.raw_score:.3f}, calibrated="
            )
            print(
                f"  - {candidate.intent} via {candidate.source}: "
                f"{raw}{candidate.score:.3f}{margin}"
            )
        if use_planner or settings.agent_router == "llm":
            outcome = planner.plan_turn(
                planner.PlannerInput(
                    message=message,
                    history=[],
                    state=planner.PlannerState(False, None, None),
                    business_name=company.name,
                    catalog_hint=catalog_lookup.catalog_terms(db, company, agent),
                    appointments_enabled=agent.appointments_enabled,
                ),
                settings=settings,
            )
            print()
            print(f"Planner ({settings.agent_router_model})")
            print(f"- origem: {outcome.source} ({outcome.latency_ms} ms)")
            if outcome.decision is None:
                print(f"- falha: {outcome.error_code} → roteador determinístico")
            else:
                decision = outcome.decision
                print(f"- route: {decision.route.value}")
                print(f"- confidence: {decision.confidence:.2f}")
                if outcome.original_route and outcome.original_route != decision.route:
                    print(f"- rota do modelo antes do corte: {outcome.original_route.value}")
                print(f"- reason: {decision.reason or '-'}")
                extracted = decision.model_dump(
                    exclude={"route", "confidence", "reason"}, exclude_none=True
                )
                print(f"- campos: {extracted}")
        print()
        print("Agenda")
        print(f"- info sobre agenda: {scheduling_policy.is_scheduling_info_only(message)}")
        print(f"- operação de agenda: {scheduling_policy.looks_like_scheduling_request(message)}")
        print()
        print("Resposta instantânea")
        print(f"- {'sim' if instant else 'não'}")
        if instant:
            print(f"- {instant}")
        print()
        print("Fontes (search_knowledge)")
        if warnings:
            print(f"- avisos: {', '.join(warnings)}")
        if not sources:
            print("- nenhuma")
        for source in sources:
            print(
                f"- {source.kind} | {source.title} | "
                f"score={source.score if source.score is not None else 0:.3f}"
            )
        print()
        print("Catálogo consultado")
        print(f"- consulta interpretada: {catalog_query}")
        if catalog_query and not catalog_items:
            print("- nenhum item")
        for item in catalog_items:
            print(
                f"- {item.kind} | {item.name} | "
                f"{format_price(item.price_mode, item.price_amount, item.currency)} | "
                f"score={item.score:.3f}"
            )
        print()
        print("System (blocos)")
        for block in built.messages[0].content.split("\n\n"):
            print(f"  {block.splitlines()[0]} ({len(block)} caracteres)")
        if built.warnings:
            print(f"- avisos de contexto: {', '.join(built.warnings)}")
        print()
        print(built.messages[0].content)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="ciro@ciro.com")
    parser.add_argument("--agent-name")
    parser.add_argument("--message", required=True)
    parser.add_argument("--planner", action="store_true", help="chama o planner do roteador")
    args = parser.parse_args()
    debug(args.email, args.message, args.agent_name, use_planner=args.planner)


if __name__ == "__main__":
    main()
