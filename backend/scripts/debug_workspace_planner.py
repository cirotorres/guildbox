"""Run only the real planner for the fictional workspace agent (no delivery or writes)."""
import argparse
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.agent_runtime import planner
from app.agents.models import Agent
from app.companies.models import CompanyProfile, User
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.knowledge import catalog_lookup


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("question")
    args = parser.parse_args()
    settings = get_settings()
    url = make_url(settings.database_url)
    if not (
        settings.network_profile == "offline"
        and settings.channel_delivery_mode == "simulated"
        and url.get_backend_name() == "postgresql"
        and url.database == "guildbox"
        and url.username == "guildbox"
        and not url.host and not url.password
        and set(url.query) <= {"host", "port"}
        and url.query.get("host") == str(args.lab.resolve() / "pgsock")
    ):
        raise SystemExit("Use o LAB sintético privado do workspace.")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "demo@example.com"))
        if user is None or user.company.name != "Barbearia Vintage Demo":
            raise SystemExit("Conta demo ausente. Execute workspace.sh seed-demo.")
        agent = db.scalar(select(Agent).where(
            Agent.company_id == user.company_id, Agent.name == "Sofia Demo"
        ))
        if agent is None:
            raise SystemExit("Funcionário Sofia Demo ausente. Confira o seed.")
        profile = db.get(CompanyProfile, user.company_id)
        # Same inputs as the stateless Playground, without usage persistence.
        data = planner.PlannerInput(
            message=args.question, history=[],
            state=planner.PlannerState(False, None, None),
            business_name=(profile.public_name if profile else None) or user.company.name,
            catalog_hint=catalog_lookup.catalog_terms(db, user.company, agent),
            appointments_enabled=agent.appointments_enabled,
        )
        messages = planner.build_planner_messages(
            data, history_limit=settings.agent_router_history_messages
        )
        print("Planner:", settings.agent_router_model, flush=True)
        print("Pergunta:", args.question, flush=True)
        print("Timeout:", settings.agent_router_timeout_seconds, "s", flush=True)
        print("Prompt:", sum(len(m.content) for m in messages), "caracteres", flush=True)
        outcome = planner.plan_turn(data, settings=settings)
        result = {
            "source": outcome.source,
            "latency_ms": outcome.latency_ms,
            "error_code": outcome.error_code,
            "error_detail": outcome.error_detail,
            "original_route": outcome.original_route,
            "decision": outcome.decision.model_dump(mode="json") if outcome.decision else None,
            "raw": outcome.raw,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print("Apenas classificação; não executa RAG, resposta final ou reserva.")
        return 0 if outcome.decision is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
