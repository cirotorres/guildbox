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
            text("SELECT status, prompt_characters, evidence_count FROM ai_usage_records")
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
