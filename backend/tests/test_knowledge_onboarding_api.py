"""Onboarding da Company (specs 0003 §6 e 0004 §1): runs, publicação e destinos."""

import uuid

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


def _create_run(client: TestClient, token: str, answers: dict | None = None):
    return client.post(
        "/api/v1/knowledge/onboarding-runs",
        json={"answers": answers or {}},
        headers=_auth(token),
    )


def _publish(client: TestClient, token: str, answers: dict):
    created = _create_run(client, token, answers)
    assert created.status_code == 201, created.text
    return client.post(
        f"/api/v1/knowledge/onboarding-runs/{created.json()['id']}/publish",
        headers=_auth(token),
    )


def _legacy_run(db_session, company_id: str, base_id: str, **fields) -> KnowledgeOnboardingRun:
    run = KnowledgeOnboardingRun(
        company_id=company_id,
        knowledge_base_id=base_id,
        template_code=fields.pop("template_code", "default_business_v2"),
        template_version=fields.pop("template_version", 2),
        status=fields.pop("status", KnowledgeOnboardingRunStatus.DRAFT),
        answers=fields.pop("answers", {"business.public_name": "Loja"}),
        **fields,
    )
    db_session.add(run)
    db_session.commit()
    return run


# --- Runs da Company (0004 §1) --------------------------------------------


def test_create_company_run_without_base(client: TestClient) -> None:
    token = _signup(client)

    created = _create_run(client, token, {"business.public_name": "Loja"})

    assert created.status_code == 201
    body = created.json()
    assert body["knowledge_base_id"] is None
    assert body["published_base_id"] is None
    assert body["agent_behavior_pending"] is False
    assert body["template_code"] == "default_business_v2"
    assert body["template_version"] == 2
    assert body["generated_preview"]["company_profile"] == {"public_name": "Loja"}


def test_second_draft_is_rejected_with_draft_id(client: TestClient) -> None:
    token = _signup(client)
    first = _create_run(client, token).json()

    second = _create_run(client, token)

    assert second.status_code == 409
    assert second.json()["detail"]["draft_run_id"] == first["id"]
    assert second.json()["detail"]["message"]


def test_company_run_lifecycle_routes(client: TestClient) -> None:
    token = _signup(client)
    run = _create_run(client, token, {"business.public_name": "Loja"}).json()

    updated = client.patch(
        f"/api/v1/knowledge/onboarding-runs/{run['id']}",
        json={"answers": {"business.public_name": "Loja Nova", "policy.delay": "15 minutos."}},
        headers=_auth(token),
    )
    preview = client.post(
        f"/api/v1/knowledge/onboarding-runs/{run['id']}/preview", headers=_auth(token)
    )
    fetched = client.get(f"/api/v1/knowledge/onboarding-runs/{run['id']}", headers=_auth(token))

    assert updated.status_code == preview.status_code == fetched.status_code == 200
    assert preview.json()["company_profile"]["public_name"] == "Loja Nova"
    assert [policy["category"] for policy in preview.json()["policies"]] == ["delay"]
    assert fetched.json()["status"] == "ready_to_publish"


def test_base_scoped_run_routes_are_gone(client: TestClient) -> None:
    token = _signup(client)
    base = _base(client, token)

    created = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs",
        json={"answers": {}},
        headers=_auth(token),
    )
    listed = client.get(
        f"/api/v1/knowledge/bases/{base['id']}/onboarding-runs", headers=_auth(token)
    )

    assert created.status_code == listed.status_code == 404


def test_list_includes_legacy_runs_with_base_id(client: TestClient, db_session) -> None:
    token = _signup(client)
    base = _base(client, token)
    legacy = _legacy_run(
        db_session,
        base["company_id"],
        base["id"],
        template_code="default_business_v1",
        template_version=1,
        status=KnowledgeOnboardingRunStatus.PUBLISHED,
        published_base_id=base["id"],
    )

    listed = client.get("/api/v1/knowledge/onboarding-runs", headers=_auth(token)).json()

    assert [(item["id"], item["knowledge_base_id"]) for item in listed] == [
        (str(legacy.id), base["id"])
    ]
    assert listed[0]["published_base_id"] == base["id"]


def test_company_runs_are_tenant_isolated(client: TestClient) -> None:
    token_a = _signup(client, "a@example.com", "Loja A")
    token_b = _signup(client, "b@example.com", "Loja B")
    run_a = _create_run(client, token_a).json()

    assert client.get(
        f"/api/v1/knowledge/onboarding-runs/{run_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert client.post(
        f"/api/v1/knowledge/onboarding-runs/{run_a['id']}/publish", headers=_auth(token_b)
    ).status_code == 404
    assert client.get("/api/v1/knowledge/onboarding-runs", headers=_auth(token_b)).json() == []
    assert _create_run(client, token_b).status_code == 201


def test_create_run_v1_is_rejected_422(client: TestClient) -> None:
    token = _signup(client)

    by_code = client.post(
        "/api/v1/knowledge/onboarding-runs",
        json={"template_code": "default_business_v1", "template_version": 1},
        headers=_auth(token),
    )
    by_version = client.post(
        "/api/v1/knowledge/onboarding-runs",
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


# --- Publicação (0003 §6 e 0004 §1) ---------------------------------------


def test_publish_v2_writes_profile_with_merge(client: TestClient) -> None:
    token = _signup(client)
    client.put(
        "/api/v1/companies/me/profile",
        json={"address": "Rua Antiga, 1", "payment_methods": ["Dinheiro"]},
        headers=_auth(token),
    )

    published = _publish(
        client,
        token,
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


def test_publish_creates_primary_base_when_missing(client: TestClient) -> None:
    token = _signup(client)

    published = _publish(client, token, {"policy.cancellation": "24h antes, sem custo."})

    assert published.status_code == 200
    bases = client.get("/api/v1/knowledge/bases", headers=_auth(token)).json()
    assert [(base["name"], base["is_primary"]) for base in bases] == [
        ("Conhecimento principal", True)
    ]
    assert published.json()["run"]["published_base_id"] == bases[0]["id"]
    assert published.json()["run"]["knowledge_base_id"] is None
    policies = client.get(
        f"/api/v1/knowledge/bases/{bases[0]['id']}/policies", headers=_auth(token)
    ).json()
    assert [policy["category"] for policy in policies] == ["cancellation"]


def test_publish_reuses_existing_primary_base(client: TestClient) -> None:
    token = _signup(client)
    primary = _base(client, token, "Principal")
    _base(client, token, "Outra")
    client.patch(
        f"/api/v1/knowledge/bases/{primary['id']}",
        json={"is_primary": True},
        headers=_auth(token),
    )

    published = _publish(
        client, token, {"faqs": [{"pergunta": "Tem Wi-Fi?", "resposta": "Sim."}]}
    )

    assert published.status_code == 200
    assert published.json()["run"]["published_base_id"] == primary["id"]
    bases = client.get("/api/v1/knowledge/bases", headers=_auth(token)).json()
    assert len(bases) == 2
    assert len(
        client.get(f"/api/v1/knowledge/bases/{primary['id']}/faqs", headers=_auth(token)).json()
    ) == 1


def test_legacy_v2_draft_with_base_publishes_into_its_base(
    client: TestClient, db_session
) -> None:
    token = _signup(client)
    primary = _base(client, token, "Principal")
    legacy_base = _base(client, token, "Legada")
    client.patch(
        f"/api/v1/knowledge/bases/{primary['id']}",
        json={"is_primary": True},
        headers=_auth(token),
    )
    run = _legacy_run(
        db_session,
        legacy_base["company_id"],
        legacy_base["id"],
        answers={"policy.delay": "15 minutos de tolerância."},
    )

    published = client.post(
        f"/api/v1/knowledge/onboarding-runs/{run.id}/publish", headers=_auth(token)
    )

    assert published.status_code == 200
    assert published.json()["run"]["published_base_id"] == legacy_base["id"]
    assert len(
        client.get(
            f"/api/v1/knowledge/bases/{legacy_base['id']}/policies", headers=_auth(token)
        ).json()
    ) == 1


def test_publish_creates_policies_tracked_by_source_code_and_updates_on_revision(
    client: TestClient,
) -> None:
    token = _signup(client)

    first = _publish(
        client,
        token,
        {
            "policy.cancellation": "Cancelamentos com 24h de antecedência.",
            "policy.delay": "Atrasos acima de 15 minutos exigem reagendamento.",
        },
    )
    revision = _publish(
        client, token, {"policy.cancellation": "Cancelamentos com 12h de antecedência."}
    )

    assert first.status_code == revision.status_code == 200
    assert first.json()["created"] == 2
    assert revision.json()["updated"] == 1
    assert revision.json()["created"] == 0
    base_id = first.json()["run"]["published_base_id"]
    policies = client.get(
        f"/api/v1/knowledge/bases/{base_id}/policies", headers=_auth(token)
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

    with_behavior = _publish(
        client,
        token,
        {"business.public_name": "Loja", "agent.tone": "acolhedor e consultivo"},
    )
    without_behavior = _publish(client, token, {"business.segment": "varejo"})

    assert with_behavior.status_code == without_behavior.status_code == 200
    assert with_behavior.json()["agent_behavior_pending"] is True
    assert with_behavior.json()["run"]["agent_behavior_pending"] is True
    assert without_behavior.json()["agent_behavior_pending"] is False
    assert with_behavior.json()["run"]["answers"]["agent.tone"] == "acolhedor e consultivo"
    listed = {
        item["id"]: item["agent_behavior_pending"]
        for item in client.get("/api/v1/knowledge/onboarding-runs", headers=_auth(token)).json()
    }
    assert listed[with_behavior.json()["run"]["id"]] is True


def test_publish_v1_draft_is_rejected_409(client: TestClient, db_session) -> None:
    token = _signup(client)
    base = _base(client, token)
    run = _legacy_run(
        db_session,
        base["company_id"],
        base["id"],
        template_code="default_business_v1",
        template_version=1,
    )

    response = client.post(
        f"/api/v1/knowledge/onboarding-runs/{run.id}/publish", headers=_auth(token)
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Template desatualizado. Crie uma nova revisão."
    assert db_session.scalar(
        select(KnowledgeOnboardingRun.status).where(KnowledgeOnboardingRun.id == run.id)
    ) == KnowledgeOnboardingRunStatus.DRAFT


def test_unknown_run_is_404(client: TestClient) -> None:
    token = _signup(client)

    assert client.get(
        f"/api/v1/knowledge/onboarding-runs/{uuid.uuid4()}", headers=_auth(token)
    ).status_code == 404


# --- Revisões (0004 §1, CA-4) ----------------------------------------------


def test_revision_copies_answers_from_published_run(client: TestClient) -> None:
    token = _signup(client)
    answers = {"business.public_name": "Loja", "agent.tone": "acolhedor e consultivo"}
    published = _publish(client, token, answers).json()["run"]

    revision = client.post(
        f"/api/v1/knowledge/onboarding-runs/{published['id']}/revisions", headers=_auth(token)
    )

    assert revision.status_code == 201
    body = revision.json()
    assert body["id"] != published["id"]
    assert body["status"] == "draft"
    assert body["answers"] == answers
    assert body["knowledge_base_id"] is None
    assert body["template_code"] == "default_business_v2"
    again = client.post(
        f"/api/v1/knowledge/onboarding-runs/{published['id']}/revisions", headers=_auth(token)
    )
    assert again.status_code == 409
    assert again.json()["detail"]["draft_run_id"] == body["id"]


def test_revision_of_unpublished_run_is_409(client: TestClient) -> None:
    token = _signup(client)
    draft = _create_run(client, token, {"business.public_name": "Loja"}).json()

    response = client.post(
        f"/api/v1/knowledge/onboarding-runs/{draft['id']}/revisions", headers=_auth(token)
    )

    assert response.status_code == 409


def test_revision_of_legacy_v1_run_keeps_compatible_answers(
    client: TestClient, db_session
) -> None:
    token = _signup(client)
    base = _base(client, token)
    legacy = _legacy_run(
        db_session,
        base["company_id"],
        base["id"],
        template_code="default_business_v1",
        template_version=1,
        status=KnowledgeOnboardingRunStatus.PUBLISHED,
        answers={"business.public_name": "Loja", "codigo_antigo": "x"},
    )

    revision = client.post(
        f"/api/v1/knowledge/onboarding-runs/{legacy.id}/revisions", headers=_auth(token)
    )

    assert revision.status_code == 201
    assert revision.json()["answers"] == {"business.public_name": "Loja"}
    assert revision.json()["template_version"] == 2


# --- R1-F1: publicação atômica ---------------------------------------------

_ATOMIC_ANSWERS = {
    "business.public_name": "Loja Atômica",
    "policy.cancellation": "24h antes, sem custo.",
    "faqs": [{"pergunta": "Tem Wi-Fi?", "resposta": "Sim."}],
    "services": [{"name": "Consulta", "preco": "100"}],
}


def _company_and_run(client: TestClient, token: str, answers: dict) -> tuple[uuid.UUID, uuid.UUID]:
    created = _create_run(client, token, answers)
    assert created.status_code == 201, created.text
    body = created.json()
    return uuid.UUID(body["company_id"]), uuid.UUID(body["id"])


def _counts(company_id: uuid.UUID) -> dict[str, int]:
    with engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT kind::text, count(*) FROM knowledge WHERE company_id = :c GROUP BY kind"
            ),
            {"c": company_id},
        ).all()
        publications = connection.execute(
            text("SELECT count(*) FROM knowledge_onboarding_publications WHERE company_id = :c"),
            {"c": company_id},
        ).scalar_one()
        bases = connection.execute(
            text("SELECT count(*) FROM knowledge_bases WHERE company_id = :c"),
            {"c": company_id},
        ).scalar_one()
    counts = {str(kind).lower(): total for kind, total in rows}
    counts["publications"] = publications
    counts["bases"] = bases
    return counts


def test_concurrent_publish_of_same_run_publishes_once(client: TestClient, monkeypatch) -> None:
    import threading

    from app.companies.models import Company
    from app.core.database import SessionLocal
    from app.knowledge import service as knowledge_service
    from app.knowledge.service import KnowledgeOnboardingConflictError

    token_b = _signup(client, "b@example.com", "Loja B")
    published_b = _publish(client, token_b, {"policy.delay": "15 minutos."})
    assert published_b.status_code == 200
    company_b = uuid.UUID(published_b.json()["run"]["company_id"])
    counts_b = _counts(company_b)

    token = _signup(client)
    company_id, run_id = _company_and_run(client, token, _ATOMIC_ANSWERS)

    first_paused = threading.Event()
    release_first = threading.Event()
    original_publish_faqs = knowledge_service._publish_faqs
    calls = {"n": 0}
    calls_lock = threading.Lock()

    def paused_publish_faqs(*args, **kwargs):
        with calls_lock:
            calls["n"] += 1
            first = calls["n"] == 1
        if first:
            first_paused.set()
            assert release_first.wait(10)
        return original_publish_faqs(*args, **kwargs)

    monkeypatch.setattr(knowledge_service, "_publish_faqs", paused_publish_faqs)
    results: dict[str, object] = {}

    def publish(name: str) -> None:
        with SessionLocal() as db:
            company = db.get(Company, company_id)
            try:
                results[name] = knowledge_service.publish_onboarding_run(db, company, run_id)
            except Exception as exc:  # noqa: BLE001 - o teste inspeciona o tipo
                db.rollback()
                results[name] = exc

    first = threading.Thread(target=publish, args=("first",))
    first.start()
    assert first_paused.wait(10)
    second = threading.Thread(target=publish, args=("second",))
    second.start()
    # O lock do run continua com a primeira publicação: a segunda espera.
    second.join(1.5)
    second_blocked = second.is_alive()
    release_first.set()
    first.join(10)
    second.join(10)

    assert second_blocked, "a segunda publicação não esperou o lock do run"
    assert isinstance(results["first"], knowledge_service.KnowledgeOnboardingPublishOut)
    assert isinstance(results["second"], KnowledgeOnboardingConflictError)
    assert calls["n"] == 1
    assert _counts(company_id) == {
        "policy": 1,
        "faq": 1,
        "service": 1,
        "publications": 3,
        "bases": 1,
    }
    with engine.begin() as connection:
        status, published_base = connection.execute(
            text(
                "SELECT status::text, published_base_id FROM knowledge_onboarding_runs "
                "WHERE id = :r"
            ),
            {"r": run_id},
        ).one()
    assert status.lower() == "published"
    assert published_base is not None
    assert _counts(company_b) == counts_b


def test_publish_failure_midway_rolls_back_everything(client: TestClient, monkeypatch) -> None:
    from app.knowledge import service as knowledge_service

    token = _signup(client)
    client.put(
        "/api/v1/companies/me/profile",
        json={"address": "Rua Antiga, 1"},
        headers=_auth(token),
    )
    profile_before = client.get("/api/v1/companies/me/profile", headers=_auth(token)).json()
    company_id, run_id = _company_and_run(client, token, _ATOMIC_ANSWERS)

    def failing_catalog(*_args, **_kwargs):
        raise RuntimeError("falha simulada no catálogo")

    monkeypatch.setattr(knowledge_service, "_publish_catalog", failing_catalog)
    failing_client = TestClient(client.app, raise_server_exceptions=False)
    failed = failing_client.post(
        f"/api/v1/knowledge/onboarding-runs/{run_id}/publish", headers=_auth(token)
    )
    assert failed.status_code == 500

    assert _counts(company_id) == {"publications": 0, "bases": 0}
    assert client.get("/api/v1/companies/me/profile", headers=_auth(token)).json() == profile_before
    run = client.get(f"/api/v1/knowledge/onboarding-runs/{run_id}", headers=_auth(token)).json()
    assert run["status"] == "draft"
    assert run["published_base_id"] is None

    monkeypatch.undo()
    retried = client.post(
        f"/api/v1/knowledge/onboarding-runs/{run_id}/publish", headers=_auth(token)
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["created"] == 3
    assert _counts(company_id)["publications"] == 3
