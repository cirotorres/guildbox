"""Métricas de prompt na telemetria de chat (spec 0005 §4, CA-11)."""

from sqlalchemy import text

from app.ai import engine
from app.ai.provider import AICompletion, AICompletionUsage, AIProviderError
from app.core.database import engine as database_engine


class _Provider:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sizes: list[int] = []

    def chat(self, messages, *, response_format=None):
        self.sizes.append(sum(len(message.content) for message in messages))
        if self.fail:
            raise AIProviderError("fora do ar")
        return AICompletion(
            content="Abrimos às 9h.",
            provider="fake",
            model="fake-chat",
            usage=AICompletionUsage(),
        )


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup(client):
    token = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": "Loja A",
            "owner_name": "Dono",
            "email": "owner@example.com",
            "password": "supersecret",
        },
    ).json()["access_token"]
    base = client.post(
        "/api/v1/knowledge/bases", json={"name": "Geral"}, headers=_auth(token)
    ).json()
    channel = client.post(
        "/api/v1/channels", json={"type": "instagram", "name": "IG"}, headers=_auth(token)
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": "Bia",
            "objective": "Atender.",
            "personality": "Prestativa.",
            "communication_tone": "Leve",
        },
        headers=_auth(token),
    ).json()
    client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": [base["id"]]},
        headers=_auth(token),
    )
    for question, answer in (
        ("Que horas abre?", "Abrimos às 9h."),
        ("Que horas fecha?", "Fechamos às 19h."),
    ):
        client.post(
            f"/api/v1/knowledge/bases/{base['id']}/faqs",
            json={"question": question, "answer": answer},
            headers=_auth(token),
        )
    return token, agent


def _usage_rows():
    with database_engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT status, prompt_characters, evidence_count FROM ai_usage_records "
                "WHERE origin <> 'router'"
            )
        ).mappings().all()


def test_usage_records_prompt_characters_and_evidence_count(client, monkeypatch) -> None:
    token, agent = _setup(client)
    provider = _Provider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Que horas abre e fecha?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    [row] = _usage_rows()
    assert row["status"] == "succeeded"
    assert row["prompt_characters"] == provider.sizes[0]
    assert row["evidence_count"] == 2


def test_usage_records_prompt_metrics_on_provider_failure(client, monkeypatch) -> None:
    token, agent = _setup(client)
    provider = _Provider(fail=True)
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Que horas abre e fecha?"},
        headers=_auth(token),
    )

    [row] = _usage_rows()
    assert row["status"] == "failed"
    assert row["prompt_characters"] == provider.sizes[0]
    assert row["evidence_count"] == 2


def test_router_call_is_recorded_with_origin_router(client, db_session) -> None:
    import json as _json

    from app.agent_runtime.planner import (
        PlannerInput,
        PlannerState,
        PlannerUsageContext,
        plan_turn,
    )
    from app.agents.models import Agent

    _token, agent_data = _setup(client)
    agent = db_session.get(Agent, agent_data["id"])

    class _Router:
        def __init__(self, content=None, error=None):
            self.content, self.error = content, error

        def chat(self, messages, *, response_format=None):
            if self.error:
                raise self.error
            return AICompletion(
                content=self.content, provider="ollama", model="router-small",
                usage=AICompletionUsage(input_tokens=7, output_tokens=2, total_tokens=9),
            )

    planner_input = PlannerInput(
        message="oi", history=[], state=PlannerState(False, None, None),
        business_name="Loja A", catalog_hint=[], appointments_enabled=False,
    )
    context = PlannerUsageContext(db=db_session, company_id=agent.company_id, agent_id=agent.id)
    ok = plan_turn(
        planner_input,
        provider=_Router(_json.dumps({"route": "social", "confidence": 0.9})),
        usage_context=context,
    )
    failed = plan_turn(planner_input, provider=_Router("não é json"), usage_context=context)
    down = plan_turn(
        planner_input, provider=_Router(error=AIProviderError("x")), usage_context=context
    )

    assert (ok.source, failed.error_code, down.error_code) == (
        "llm", "invalid_json", "provider_error"
    )
    with database_engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT origin, status, model, total_tokens, failure_code, "
                "measured_duration_ms, prompt_characters FROM ai_usage_records "
                "ORDER BY started_at"
            )
        ).mappings().all()
    assert [row["origin"] for row in rows] == ["router", "router", "router"]
    assert [row["status"] for row in rows] == ["succeeded", "failed", "failed"]
    assert [row["failure_code"] for row in rows] == [None, "invalid_json", "provider_error"]
    assert rows[0]["model"] == "router-small" and rows[0]["total_tokens"] == 9
    assert all(row["measured_duration_ms"] is not None for row in rows)
    assert all(row["prompt_characters"] > 0 for row in rows)
