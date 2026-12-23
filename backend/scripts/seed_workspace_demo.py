"""Create one fictional workspace tenant, using existing domain services."""
import argparse
import os
import uuid
from pathlib import Path

# This script is intentionally limited to the private, synthetic workspace DB.
# Index synchronously below; do not enqueue duplicate jobs during seeding.
os.environ["STRUCTURED_INDEX_AUTO_ENABLED"] = "false"

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.agents import service as agents  # noqa: E402
from app.agents.schemas import AgentCreate  # noqa: E402
from app.auth import service as auth  # noqa: E402
from app.channels import service as channels  # noqa: E402
from app.channels.schemas import ChannelCreate  # noqa: E402
from app.companies.models import User, UserRole  # noqa: E402
from app.companies.schemas import SignupRequest  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.knowledge import service as knowledge_service  # noqa: E402
from app.knowledge.schemas import KnowledgeBaseUpdate  # noqa: E402
from app.knowledge.structured_indexing import index_structured_knowledge_base  # noqa: E402
from scripts.seed_barbershop_knowledge_demo import seed  # noqa: E402

EMAIL = "demo@example.com"
PASSWORD = "GuildBoxDemo!2026"
COMPANY = "Barbearia Vintage Demo"
AGENT = "Sofia Demo"
CHANNEL = "Instagram Demo"


def guard(lab: Path) -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    if not (
        settings.network_profile == "offline"
        and settings.channel_delivery_mode == "simulated"
        and url.get_backend_name() == "postgresql"
        and url.database == "guildbox"
        and url.username == "guildbox"
        and not url.host
        and not url.password
        and set(url.query) <= {"host", "port"}
        and url.query.get("host") == str(lab.resolve() / "pgsock")
    ):
        raise SystemExit("Refusing seed: expected private synthetic offline DB.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", required=True, type=Path)
    args = parser.parse_args()
    guard(args.lab)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == EMAIL))
        if user is None:
            company, user, _ = auth.signup(db, SignupRequest(
                company_name=COMPANY, owner_name="Owner Demo", email=EMAIL,
                password=PASSWORD,
            ))
        else:
            user = auth.authenticate(db, EMAIL, PASSWORD)
            company = user.company
            if company.name != COMPANY or user.role != UserRole.OWNER:
                raise SystemExit("Existing account is not the expected demo owner.")
    # Seed before creating an Agent, so the demo base becomes the primary base.
    result = seed(EMAIL, COMPANY, link_agents=True)
    base_id = uuid.UUID(result["knowledge_base_id"])
    with SessionLocal() as db:
        user = auth.authenticate(db, EMAIL, PASSWORD)
        company = user.company
        base = knowledge_service.get(db, company, base_id)
        if not base.is_primary:
            knowledge_service.update(db, company, base_id, KnowledgeBaseUpdate(is_primary=True))
        existing_channels = channels.list_channels(db, company)
        channel = next((c for c in existing_channels if c.name == CHANNEL), None)
        if channel is None:
            channel = channels.create_channel(
                db, company, ChannelCreate(type="instagram", name=CHANNEL)
            )
        existing_agents = agents.list_agents(db, company, channel.id)
        agent = next((a for a in existing_agents if a.name == AGENT), None)
        if agent is None:
            agent = agents.create_agent(db, company, AgentCreate(
                channel_id=channel.id, name=AGENT,
                objective="Atender clientes e auxiliar com agendamentos da barbearia.",
                personality="Cordial, objetiva e prestativa.",
                communication_tone="Profissional e acolhedor",
                appointments_enabled=True, timezone="America/Fortaleza",
                knowledge_base_ids=[base_id],
                never_promise=["Não inventar informações ou confirmar reservas inexistentes."],
            ))
        if channel.external_account_id:
            raise SystemExit("Refusing demo seed: channel has an external account.")
        agent = agents.activate_agent(db, company, agent.id)
        agent_id = agent.id
    with SessionLocal() as db:
        user = auth.authenticate(db, EMAIL, PASSWORD)
        indexed = index_structured_knowledge_base(db, user.company, base_id)
    print(f"DEMO_READY: {COMPANY}; agent={agent_id}; indexed={indexed.indexed}")
    print(f"Synthetic login: {EMAIL} / {PASSWORD}")


if __name__ == "__main__":
    main()
