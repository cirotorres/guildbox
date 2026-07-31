"""Depura uma mensagem sem persistir resposta nem enviar por canal.

Uso no container:
    python /app/scripts/debug_agent_message.py --email ciro@ciro.com --message "Legal"
"""

import argparse

from sqlalchemy import func, select

from app.agent_runtime.intent_classifier import classify_intent_decision
from app.agent_runtime.intents import detect_intent
from app.agents.models import Agent
from app.ai import instant_responses, retrieval
from app.companies.models import User
from app.core.database import SessionLocal
from app.scheduling import policy as scheduling_policy


def debug(email: str, message: str, agent_name: str | None) -> None:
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

        decision = classify_intent_decision(message)
        instant = instant_responses.answer_if_instant(agent, message)
        structured = retrieval.search_structured_knowledge(
            db,
            user.company,
            agent.id,
            message,
            limit=5,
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
        print("Fontes estruturadas")
        if not structured.evidence:
            print("- nenhuma")
        for source in structured.evidence:
            print(
                f"- {source.kind} | {source.title} | "
                f"score={source.score if source.score is not None else 0:.3f}"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="ciro@ciro.com")
    parser.add_argument("--agent-name")
    parser.add_argument("--message", required=True)
    args = parser.parse_args()
    debug(args.email, args.message, args.agent_name)


if __name__ == "__main__":
    main()
