"""Migração de dados da spec 0003 (CA-12): pré-A → A → B → head.

Cenários semeados no schema anterior à 0003:
(a) Base com 1 Agent e regras de onboarding `agent.tone`/`agent.boundaries`;
(b) Base com 2 Agents e as mesmas regras;
(c) regra manual;
(d) FAQs sintéticas de onboarding com run publicado.
"""

import importlib.util
import json
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine

BACKEND_DIR = Path(__file__).resolve().parents[1]
BEFORE_0003 = "b6a4f8d2c913"
REVISION_A = "b141b129d766"
REVISION_B = "68a3dc740060"
MIGRATION_B_PATH = (
    BACKEND_DIR
    / "migrations"
    / "versions"
    / f"{REVISION_B}_company_rules_to_profile_policies_agent.py"
)

TONE_RULE = (
    "Tom: cordial, simples e objetivo. Uso de emojis: usar poucos emojis quando fizer "
    "sentido. Identificação: Sou um assistente virtual da empresa e posso tirar dúvidas "
    "iniciais.."
)
BOUNDARIES_A = (
    "Chame humano quando: cliente irritado; pedido fora do escopo. Não ofereça: "
    "atendimento domiciliar. Não responda sobre: política. Nunca prometa: resultado garantido."
)
BOUNDARIES_B = (
    "Chame humano quando: reclamação. Não ofereça: coloração. Nunca prometa: desconto."
)


def _alembic_config() -> Config:
    # Sem arquivo .ini: o env.py não reconfigura o logging do processo de testes.
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str, company: str) -> tuple[str, str]:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert response.status_code == 201
    token = response.json()["access_token"]
    company_id = client.get("/api/v1/companies/me", headers=_auth(token)).json()["id"]
    return token, company_id


def _base(client: TestClient, token: str, name: str) -> str:
    response = client.post("/api/v1/knowledge/bases", json={"name": name}, headers=_auth(token))
    assert response.status_code == 201
    return response.json()["id"]


def _agent(client: TestClient, token: str, name: str, base_ids: list[str]) -> str:
    channel = client.post(
        "/api/v1/channels", json={"type": "instagram", "name": name}, headers=_auth(token)
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": name,
            "objective": "Atender.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
        },
        headers=_auth(token),
    ).json()
    assert client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": base_ids},
        headers=_auth(token),
    ).status_code == 200
    return agent["id"]


def _seed_old_schema(company_id: str, bases: dict[str, str]) -> dict[str, str]:
    """Insere dados no schema anterior à 0003, como o código antigo faria."""
    ids: dict[str, str] = {}
    with engine.begin() as connection:

        def run(base_key: str, answers: dict, published_at: str) -> str:
            run_id = str(uuid.uuid4())
            connection.execute(
                text(
                    "INSERT INTO knowledge_onboarding_runs (id, company_id, knowledge_base_id, "
                    "template_code, template_version, status, answers, completion_score, "
                    "published_at) VALUES (:id, :company, :base, 'default_business_v1', 1, "
                    "'published', CAST(:answers AS jsonb), 80, CAST(:published AS timestamptz))"
                ),
                {
                    "id": run_id,
                    "company": company_id,
                    "base": bases[base_key],
                    "answers": json.dumps(answers),
                    "published": published_at,
                },
            )
            return run_id

        def knowledge(base_key: str, kind: str) -> str:
            knowledge_id = str(uuid.uuid4())
            connection.execute(
                text(
                    "INSERT INTO knowledge (id, company_id, knowledge_base_id, kind, status) "
                    "VALUES (:id, :company, :base, :kind, 'active')"
                ),
                {"id": knowledge_id, "company": company_id, "base": bases[base_key], "kind": kind},
            )
            return knowledge_id

        def rule(base_key: str, title: str, instruction: str, priority: int) -> str:
            knowledge_id = knowledge(base_key, "company_rule")
            connection.execute(
                text(
                    "INSERT INTO company_rules (knowledge_id, title, instruction, priority) "
                    "VALUES (:id, :title, :instruction, :priority)"
                ),
                {
                    "id": knowledge_id,
                    "title": title,
                    "instruction": instruction,
                    "priority": priority,
                },
            )
            return knowledge_id

        def faq(base_key: str, question: str, answer: str) -> str:
            knowledge_id = knowledge(base_key, "faq")
            connection.execute(
                text(
                    "INSERT INTO frequently_asked_questions (knowledge_id, question, answer) "
                    "VALUES (:id, :question, :answer)"
                ),
                {"id": knowledge_id, "question": question, "answer": answer},
            )
            return knowledge_id

        def publication(run_id: str, base_key: str, source: str, kind: str, target: str) -> None:
            connection.execute(
                text(
                    "INSERT INTO knowledge_onboarding_publications (id, company_id, run_id, "
                    "knowledge_base_id, source_code, target_kind, target_id, action) VALUES "
                    "(:id, :company, :run, :base, :source, :kind, :target, 'created')"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "company": company_id,
                    "run": run_id,
                    "base": bases[base_key],
                    "source": source,
                    "kind": kind,
                    "target": target,
                },
            )

        old_run = run("single", {"business.public_name": "Nome Antigo"}, "2026-07-01T10:00:00Z")
        latest_run = run(
            "single",
            {
                "business.public_name": "Barbearia Vintage",
                "business.segment": "barbearia",
                "business.short_description": "Cuidados masculinos.",
                "business.main_offers": ["Corte", "Barba"],
                "business.address": "Rua das Acácias, 128",
                "business.service_hours": "Segunda a sexta, 8h às 19h.",
                "business.payment_methods": "PIX\nCartão",
            },
            "2026-08-01T10:00:00Z",
        )
        shared_run = run("shared", {}, "2026-08-02T10:00:00Z")

        ids["tone_a"] = rule("single", "Tom de atendimento", TONE_RULE, 10)
        ids["boundaries_a"] = rule("single", "Limites e transferência humana", BOUNDARIES_A, 20)
        publication(old_run, "single", "agent.tone", "company_rule", ids["tone_a"])
        publication(latest_run, "single", "agent.tone", "company_rule", ids["tone_a"])
        publication(latest_run, "single", "agent.boundaries", "company_rule", ids["boundaries_a"])

        ids["tone_b"] = rule("shared", "Tom de atendimento", TONE_RULE, 10)
        ids["boundaries_b"] = rule("shared", "Limites e transferência humana", BOUNDARIES_B, 20)
        publication(shared_run, "shared", "agent.tone", "company_rule", ids["tone_b"])
        publication(shared_run, "shared", "agent.boundaries", "company_rule", ids["boundaries_b"])

        ids["manual"] = rule("manual", "Sinal", "Agendamentos exigem sinal de 30%.", 5)

        for source, question in (
            ("business.identity", "Quem é a empresa e o que ela oferece?"),
            ("business.address", "Qual é o endereço da empresa?"),
            ("business.service_hours", "Qual é o horário de atendimento?"),
            ("business.payment_methods", "Quais formas de pagamento são aceitas?"),
        ):
            ids[source] = faq("single", question, "Resposta sintética.")
            publication(latest_run, "single", source, "faq", ids[source])
        ids["faq_manual"] = faq("single", "Tem Wi-Fi?", "Sim.")
        ids["faq_onboarding"] = faq("single", "Atende criança?", "Sim.")
        publication(latest_run, "single", "faqs.1", "faq", ids["faq_onboarding"])

        vector = "[" + ",".join(["0"] * 767 + ["1"]) + "]"
        connection.execute(
            text(
                "INSERT INTO structured_knowledge_embeddings (knowledge_id, knowledge_base_id, "
                "company_id, kind, title, content, content_hash, embedding, embedding_model, "
                "embedding_dimensions, indexed_at) VALUES (:id, :base, :company, 'company_rule', "
                "'Tom', 'Tom', 'hash', CAST(:vector AS vector), 'fake', 768, now())"
            ),
            {"id": ids["tone_a"], "base": bases["single"], "company": company_id, "vector": vector},
        )
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_status = 'ready' WHERE id = :id"
            ),
            {"id": bases["single"]},
        )
    return ids


def _scalar(sql: str, **params):
    with engine.begin() as connection:
        return connection.execute(text(sql), params).scalar_one()


def _row(sql: str, **params):
    with engine.begin() as connection:
        return connection.execute(text(sql), params).mappings().one()


@pytest.mark.migration
def test_migration_moves_rules_and_synthetic_faqs(client: TestClient) -> None:
    token, company_id = _signup(client, "owner@example.com", "Loja A")
    _other_token, other_company_id = _signup(client, "z@example.com", "Loja Z")
    bases = {
        "single": _base(client, token, "Base única"),
        "shared": _base(client, token, "Base compartilhada"),
        "manual": _base(client, token, "Base manual"),
    }
    _base(client, _other_token, "Base da Loja Z")
    agent_single = _agent(client, token, "Atendente único", [bases["single"]])
    agent_one = _agent(client, token, "Atendente 1", [bases["shared"]])
    agent_two = _agent(client, token, "Atendente 2", [bases["shared"]])

    config = _alembic_config()
    engine.dispose()
    try:
        command.downgrade(config, BEFORE_0003)
        ids = _seed_old_schema(company_id, bases)

        command.upgrade(config, REVISION_A)
        # A é só schema: regras e FAQs intactas, Perfil ainda vazio.
        assert _scalar("SELECT count(*) FROM company_rules") == 5
        assert _scalar("SELECT count(*) FROM knowledge WHERE kind = 'company_rule'") == 5
        assert _scalar("SELECT count(*) FROM company_profiles") == 0

        command.upgrade(config, REVISION_B)
        command.upgrade(config, "head")

        # (a) Base com um Agent: comportamento copiado e regras arquivadas.
        agent = _row("SELECT * FROM agents WHERE id = :id", id=agent_single)
        assert agent["communication_tone"] == "cordial, simples e objetivo"
        assert agent["emoji_usage"] == "few"
        assert agent["disclosure"] == (
            "Sou um assistente virtual da empresa e posso tirar dúvidas iniciais."
        )
        assert agent["handoff_rules"] == ["cliente irritado", "pedido fora do escopo"]
        assert agent["forbidden_topics"] == ["política"]
        assert agent["never_promise"] == ["resultado garantido"]
        for key in ("tone_a", "boundaries_a", "tone_b", "boundaries_b"):
            archived = _row("SELECT kind, status FROM knowledge WHERE id = :id", id=ids[key])
            assert dict(archived) == {"kind": "policy", "status": "archived"}, key
        rewritten = _scalar(
            "SELECT count(*) FROM knowledge_onboarding_publications WHERE source_code LIKE "
            "'agent.%' AND target_kind = 'agent_behavior' AND action = 'archived' "
            "AND target_id IS NULL"
        )
        assert rewritten == 5

        # (b) Base com dois Agents: regras arquivadas, Agents intactos.
        for agent_id in (agent_one, agent_two):
            untouched = _row("SELECT * FROM agents WHERE id = :id", id=agent_id)
            assert untouched["communication_tone"] == "Profissional"
            assert untouched["emoji_usage"] == "few"
            assert untouched["disclosure"] is None
            assert untouched["handoff_rules"] == []
            assert untouched["never_promise"] == []

        # (c) Regra manual vira política "other", ativa, com o mesmo conteúdo.
        manual = _row(
            "SELECT k.kind, k.status, p.title, p.content, p.category, p.priority "
            "FROM knowledge k JOIN customer_policies p ON p.knowledge_id = k.id "
            "WHERE k.id = :id",
            id=ids["manual"],
        )
        assert dict(manual) == {
            "kind": "policy",
            "status": "active",
            "title": "Sinal",
            "content": "Agendamentos exigem sinal de 30%.",
            "category": "other",
            "priority": 5,
        }

        # (d) Perfil preenchido pelo run publicado mais recente; FAQs sintéticas arquivadas.
        profile = _row("SELECT * FROM company_profiles WHERE company_id = :id", id=company_id)
        assert profile["public_name"] == "Barbearia Vintage"
        assert profile["segment"] == "barbearia"
        assert profile["main_offers"] == ["Corte", "Barba"]
        assert profile["address"] == "Rua das Acácias, 128"
        assert profile["service_hours"] == "Segunda a sexta, 8h às 19h."
        assert profile["payment_methods"] == ["PIX", "Cartão"]
        assert profile["not_served"] == ["atendimento domiciliar", "coloração"]
        for source in (
            "business.identity",
            "business.address",
            "business.service_hours",
            "business.payment_methods",
        ):
            assert _scalar("SELECT status FROM knowledge WHERE id = :id", id=ids[source]) == (
                "archived"
            )
            assert _scalar(
                "SELECT action FROM knowledge_onboarding_publications WHERE source_code = :s",
                s=source,
            ) == "archived"
        assert _scalar("SELECT status FROM knowledge WHERE id = :id", id=ids["faq_manual"]) == (
            "active"
        )
        assert _scalar(
            "SELECT status FROM knowledge WHERE id = :id", id=ids["faq_onboarding"]
        ) == "active"

        # Base principal: a Base ativa mais antiga de cada Company.
        assert _scalar(
            "SELECT name FROM knowledge_bases WHERE company_id = :id AND is_primary", id=company_id
        ) == "Base única"
        assert _scalar(
            "SELECT name FROM knowledge_bases WHERE company_id = :id AND is_primary",
            id=other_company_id,
        ) == "Base da Loja Z"
        assert _scalar(
            "SELECT count(*) FROM company_profiles WHERE company_id = :id", id=other_company_id
        ) == 0

        # Índice estruturado das Bases afetadas apagado e marcado como pendente.
        assert _scalar("SELECT count(*) FROM structured_knowledge_embeddings") == 0
        assert _scalar(
            "SELECT structured_index_status FROM knowledge_bases WHERE id = :id",
            id=bases["single"],
        ) == "pending"

        assert _scalar("SELECT to_regclass('public.company_rules') IS NULL") is True
        assert _scalar(
            "SELECT count(*) FROM knowledge WHERE kind = 'company_rule'"
        ) == 0
        assert _scalar(
            "SELECT count(*) FROM knowledge_onboarding_publications "
            "WHERE target_kind = 'company_rule'"
        ) == 0
        command.check(config)
    finally:
        command.upgrade(config, "head")
        engine.dispose()


def _migration_b_module():
    spec = importlib.util.spec_from_file_location("migration_0003_b", MIGRATION_B_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.no_db
def test_parse_legacy_boundaries_rule() -> None:
    migration = _migration_b_module()

    assert migration.parse_legacy_rule(BOUNDARIES_A) == {
        "Chame humano quando": "cliente irritado; pedido fora do escopo",
        "Não ofereça": "atendimento domiciliar",
        "Não responda sobre": "política",
        "Nunca prometa": "resultado garantido",
    }
    assert migration.parse_legacy_rule(TONE_RULE) == {
        "Tom": "cordial, simples e objetivo",
        "Uso de emojis": "usar poucos emojis quando fizer sentido",
        "Identificação": "Sou um assistente virtual da empresa e posso tirar dúvidas iniciais.",
    }
    assert migration.split_items("a; b ;; c.") == ["a", "b", "c"]
    assert migration.emoji_usage("não usar emojis") == "none"
    assert migration.emoji_usage("usar emojis com frequência moderada") == "moderate"
    assert migration.emoji_usage("à vontade") is None
    assert migration.parse_legacy_rule("Texto livre editado pelo Owner") == {}
