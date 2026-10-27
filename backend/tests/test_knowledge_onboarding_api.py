"""Publicação do onboarding por destino (spec 0003 §6): Perfil, políticas e Base."""

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.database import engine
from app.knowledge.models import KnowledgeOnboardingRun, KnowledgeOnboardingRunStatus


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str = "owner@example.com", company: str = "Loja A") -> str:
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
    return response.json()["access_token"]


def _base(client: TestClient, token: str, name: str = "Geral") -> dict:
    response = client.post("/api/v1/knowledge/bases", json={"name": name}, headers=_auth(token))
    assert response.status_code == 201
    return response.json()


def _publish(client: TestClient, token: str, base_id: str, answers: dict):
    created = client.post(
        f"/api/v1/knowledge/bases/{base_id}/onboarding-runs",
        json={"answers": answers},
        headers=_auth(token),
    )
    assert created.status_code == 201, created.text
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/onboarding-runs/{created.json()['id']}/publish",
        headers=_auth(token),
    )


def test_create_run_defaults_to_v2(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)

    created = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs",
        json={"answers": {"business.public_name": "Loja"}},
        headers=_auth(token),
    )

    assert created.status_code == 201
    assert created.json()["template_code"] == "default_business_v2"
    assert created.json()["template_version"] == 2
    assert created.json()["generated_preview"]["company_profile"] == {"public_name": "Loja"}


def test_create_run_v1_is_rejected_422(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)

    by_code = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs",
        json={"template_code": "default_business_v1", "template_version": 1},
        headers=_auth(token),
    )
    by_version = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs",
        json={"template_code": "default_business_v2", "template_version": 1},
        headers=_auth(token),
    )

    assert by_code.status_code == by_version.status_code == 422
    assert by_code.json()["detail"] == (
        "Template de onboarding desatualizado. Use default_business_v2."
    )
    assert client.get(
        "/api/v1/knowledge/onboarding-templates/default_business_v1", headers=_auth(token)
    ).status_code == 200


def test_publish_v2_writes_profile_with_merge(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)
    client.put(
        "/api/v1/companies/me/profile",
        json={"address": "Rua Antiga, 1", "payment_methods": ["Dinheiro"]},
        headers=_auth(token),
    )

    published = _publish(
        client,
        token,
        base["id"],
        {
            "business.public_name": "Barbearia Vintage",
            "business.service_hours": "Segunda a sexta, 9h às 18h.",
            "business.payment_methods": [],
        },
    )

    assert published.status_code == 200, published.text
    profile = client.get("/api/v1/companies/me/profile", headers=_auth(token)).json()
    assert profile["public_name"] == "Barbearia Vintage"
    assert profile["service_hours"] == "Segunda a sexta, 9h às 18h."
    assert profile["address"] == "Rua Antiga, 1"
    assert profile["payment_methods"] == ["Dinheiro"]
    assert profile["content_version"] == 3
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM knowledge WHERE kind = 'faq'")
        ).scalar_one() == 0


def test_publish_creates_policies_tracked_by_source_code_and_updates_on_revision(
    client: TestClient,
) -> None:
    token = _signup(client)
    base = _base(client, token)

    first = _publish(
        client,
        token,
        base["id"],
        {
            "policy.cancellation": "Cancelamentos com 24h de antecedência.",
            "policy.delay": "Atrasos acima de 15 minutos exigem reagendamento.",
        },
    )
    revision = _publish(
        client,
        token,
        base["id"],
        {"policy.cancellation": "Cancelamentos com 12h de antecedência."},
    )

    assert first.status_code == revision.status_code == 200
    assert first.json()["created"] == 2
    assert revision.json()["updated"] == 1
    assert revision.json()["created"] == 0
    policies = client.get(
        f"/api/v1/knowledge/bases/{base['id']}/policies", headers=_auth(token)
    ).json()
    assert sorted((policy["category"], policy["content"]) for policy in policies) == [
        ("cancellation", "Cancelamentos com 12h de antecedência."),
        ("delay", "Atrasos acima de 15 minutos exigem reagendamento."),
    ]
    with engine.begin() as connection:
        tracked = connection.execute(
            text(
                "SELECT source_code, target_kind, action FROM knowledge_onboarding_publications "
                "ORDER BY created_at"
            )
        ).all()
    assert [tuple(row) for row in tracked] == [
        ("policy.cancellation", "policy", "created"),
        ("policy.delay", "policy", "created"),
        ("policy.cancellation", "policy", "updated"),
    ]


def test_publish_reports_agent_behavior_pending(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)

    with_behavior = _publish(
        client,
        token,
        base["id"],
        {"business.public_name": "Loja", "agent.tone": "acolhedor e consultivo"},
    )
    without_behavior = _publish(client, token, base["id"], {"business.segment": "varejo"})

    assert with_behavior.status_code == without_behavior.status_code == 200
    assert with_behavior.json()["agent_behavior_pending"] is True
    assert without_behavior.json()["agent_behavior_pending"] is False
    run = with_behavior.json()["run"]
    assert run["answers"]["agent.tone"] == "acolhedor e consultivo"


def test_publish_ensures_primary_base_and_works_on_non_primary_base(
    client: TestClient,
) -> None:
    token = _signup(client)
    primary = _base(client, token, name="Principal")
    other = _base(client, token, name="Outra")
    client.patch(
        f"/api/v1/knowledge/bases/{primary['id']}",
        json={"is_primary": True},
        headers=_auth(token),
    )

    published = _publish(
        client, token, other["id"], {"business.public_name": "Loja", "faqs": [
            {"pergunta": "Tem Wi-Fi?", "resposta": "Sim, para clientes."}
        ]}
    )

    assert published.status_code == 200
    assert client.get(
        "/api/v1/companies/me/profile", headers=_auth(token)
    ).json()["public_name"] == "Loja"
    assert len(
        client.get(f"/api/v1/knowledge/bases/{other['id']}/faqs", headers=_auth(token)).json()
    ) == 1
    bases = client.get("/api/v1/knowledge/bases", headers=_auth(token)).json()
    assert [base["name"] for base in bases if base["is_primary"]] == ["Principal"]


def test_first_publish_creates_primary_base_when_missing(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)

    assert _publish(client, token, base["id"], {"business.public_name": "Loja"}).status_code == 200

    bases = client.get("/api/v1/knowledge/bases", headers=_auth(token)).json()
    assert [item["name"] for item in bases if item["is_primary"]] == ["Conhecimento principal"]


def test_publish_v1_draft_is_rejected_409(client: TestClient, db_session) -> None:
    token = _signup(client)
    base = _base(client, token)
    run = KnowledgeOnboardingRun(
        company_id=base["company_id"],
        knowledge_base_id=base["id"],
        template_code="default_business_v1",
        template_version=1,
        status=KnowledgeOnboardingRunStatus.DRAFT,
        answers={"business.public_name": "Loja"},
    )
    db_session.add(run)
    db_session.commit()

    response = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs/{run.id}/publish",
        headers=_auth(token),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Template desatualizado. Crie uma nova revisão."
    assert db_session.scalar(
        select(KnowledgeOnboardingRun.status).where(KnowledgeOnboardingRun.id == run.id)
    ) == KnowledgeOnboardingRunStatus.DRAFT
    fetched = client.get(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs/{run.id}", headers=_auth(token)
    )
    assert fetched.status_code == 200
