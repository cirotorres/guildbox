"""Reindexação automática por job (spec 0007 §2) e recuperação de órfãos (E4)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.database import engine
from app.knowledge import service as knowledge_service
from app.knowledge import structured_indexing
from app.knowledge.models import KnowledgeBase
from app.workers import tasks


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


def _base_row(base_id: str) -> dict:
    with engine.begin() as connection:
        return dict(
            connection.execute(
                text("SELECT * FROM knowledge_bases WHERE id = :id"), {"id": base_id}
            ).mappings().one()
        )


@pytest.fixture
def sent(monkeypatch) -> list[str]:
    """Liga a reindexação automática e troca o envio ao Dramatiq por uma lista."""
    calls: list[str] = []
    monkeypatch.setattr(get_settings(), "structured_index_auto_enabled", True)
    monkeypatch.setattr(tasks.index_structured_knowledge_base, "send", calls.append)
    return calls


class CountingEmbeddings:
    def __init__(self, on_embed=None) -> None:
        self.calls = 0
        self.on_embed = on_embed

    def embed(self, inputs):
        self.calls += 1
        if self.on_embed:
            self.on_embed()
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        return [[1.0] + [0.0] * 767 for _ in values]


class FailingEmbeddings:
    def embed(self, inputs):
        raise RuntimeError("provedor de embeddings fora do ar")


# --- Enfileiramento por requisição (CA-5, CA-9) ----------------------------


def test_faq_create_queues_base_and_sends_one_job(client: TestClient, sent) -> None:
    token = _signup(client)
    base = _base(client, token)

    created = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem Wi-Fi?", "answer": "Sim."},
        headers=_auth(token),
    )

    assert created.status_code == 201
    assert sent == [base["id"]]
    row = _base_row(base["id"])
    assert row["structured_index_status"] == "queued"
    assert row["structured_index_requested_at"] is not None


def test_publish_run_with_five_items_sends_one_job(client: TestClient, sent) -> None:
    token = _signup(client)
    run = client.post(
        "/api/v1/knowledge/onboarding-runs",
        json={
            "answers": {
                "business.public_name": "Loja",
                "faqs": [
                    {"pergunta": f"Pergunta {index}?", "resposta": f"Resposta {index}."}
                    for index in range(3)
                ],
                "services": [{"name": "Corte"}, {"name": "Barba"}],
            }
        },
        headers=_auth(token),
    ).json()

    published = client.post(
        f"/api/v1/knowledge/onboarding-runs/{run['id']}/publish", headers=_auth(token)
    )

    assert published.status_code == 200
    assert published.json()["created"] == 5
    assert sent == [published.json()["run"]["published_base_id"]]


def test_failed_request_sends_nothing_and_stays_recoverable(
    client: TestClient, sent, monkeypatch
) -> None:
    from app.core.exceptions import DomainError

    token = _signup(client)
    base = _base(client, token)
    original = knowledge_service.create_faq

    def create_then_fail(*args, **kwargs):
        original(*args, **kwargs)
        raise DomainError("falha depois de persistir")

    monkeypatch.setattr(knowledge_service, "create_faq", create_then_fail)

    response = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem Wi-Fi?", "answer": "Sim."},
        headers=_auth(token),
    )

    assert response.status_code == 400
    assert sent == []
    # A Base ficou queued sem job: a recuperação (E4) precisa encontrá-la.
    assert _base_row(base["id"])["structured_index_status"] == "queued"
    later = datetime.now(UTC) + timedelta(seconds=10_000)
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        assert structured_indexing.reconcile_structured_indexes(db, now=later) == 1
    assert sent == [base["id"]]


def test_profile_update_requests_primary_reindex_only_on_change(
    client: TestClient, sent
) -> None:
    token = _signup(client)
    primary = client.post("/api/v1/knowledge/bases/primary", headers=_auth(token)).json()
    version = _base_row(primary["id"])["content_version"]

    client.put(
        "/api/v1/companies/me/profile", json={"public_name": "Loja"}, headers=_auth(token)
    )
    client.put(
        "/api/v1/companies/me/profile", json={"public_name": "Loja"}, headers=_auth(token)
    )

    assert sent == [primary["id"]]
    row = _base_row(primary["id"])
    assert row["structured_index_status"] == "queued"
    assert row["content_version"] == version + 1


def test_auto_disabled_keeps_manual_pending(client: TestClient, monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(tasks.index_structured_knowledge_base, "send", calls.append)
    token = _signup(client)
    base = _base(client, token)

    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem Wi-Fi?", "answer": "Sim."},
        headers=_auth(token),
    )

    assert calls == []
    assert _base_row(base["id"])["structured_index_status"] == "pending"


def test_broker_failure_does_not_break_request(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "structured_index_auto_enabled", True)

    def broker_down(_base_id):
        raise ConnectionError("redis indisponível")

    monkeypatch.setattr(tasks.index_structured_knowledge_base, "send", broker_down)
    token = _signup(client)
    base = _base(client, token)

    created = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem Wi-Fi?", "answer": "Sim."},
        headers=_auth(token),
    )

    assert created.status_code == 201
    assert _base_row(base["id"])["structured_index_status"] == "queued"


# --- Job (CA-6, CA-7) ------------------------------------------------------


def _queued_base(client: TestClient, token: str) -> dict:
    base = _base(client, token, f"Base {uuid.uuid4().hex[:8]}")
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem Wi-Fi?", "answer": "Sim."},
        headers=_auth(token),
    )
    return base


def test_job_indexes_queued_base_and_sets_version(client: TestClient, sent, monkeypatch) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    provider = CountingEmbeddings()
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)

    assert structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"])) is True

    row = _base_row(base["id"])
    assert row["structured_index_status"] == "ready"
    assert row["structured_index_version"] == row["content_version"]
    assert row["structured_index_error"] is None
    assert provider.calls == 1


def test_job_skips_when_already_indexed(client: TestClient, sent, monkeypatch) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", CountingEmbeddings)
    structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"]))
    provider = CountingEmbeddings()
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)

    again = structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"]))
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE knowledge_bases SET structured_index_status = 'queued' WHERE id = :id"),
            {"id": base["id"]},
        )
    same_version = structured_indexing.index_structured_knowledge_base_by_id(
        uuid.UUID(base["id"])
    )

    assert again is False
    assert same_version is False
    assert provider.calls == 0
    assert _base_row(base["id"])["structured_index_status"] == "ready"


def test_job_requeues_when_version_advanced_during_indexing(
    client: TestClient, sent, monkeypatch
) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    sent.clear()

    def concurrent_edit():
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE knowledge_bases SET content_version = content_version + 1 "
                    "WHERE id = :id"
                ),
                {"id": base["id"]},
            )

    provider = CountingEmbeddings(on_embed=concurrent_edit)
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)
    started_version = _base_row(base["id"])["content_version"]

    structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"]))

    row = _base_row(base["id"])
    assert row["structured_index_status"] == "queued"
    assert row["structured_index_version"] == started_version
    assert row["content_version"] == started_version + 1
    assert sent == [base["id"]]


def test_job_marks_failed_with_error(client: TestClient, sent, monkeypatch) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", FailingEmbeddings)

    assert structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"])) is False

    row = _base_row(base["id"])
    assert row["structured_index_status"] == "failed"
    assert "provedor de embeddings fora do ar" in row["structured_index_error"]


# --- Recuperação de órfãos (E4) -------------------------------------------


def test_reconcile_requeues_orphan_queued_base_after_grace(
    client: TestClient, sent, db_session
) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    sent.clear()
    now = datetime.now(UTC)

    early = structured_indexing.reconcile_structured_indexes(db_session, now=now)
    late = structured_indexing.reconcile_structured_indexes(
        db_session, now=now + timedelta(seconds=10_000)
    )
    repeated = structured_indexing.reconcile_structured_indexes(
        db_session, now=now + timedelta(seconds=10_001)
    )

    assert early == 0
    assert late == 1
    assert repeated == 0  # requested_at renovado: idempotente dentro da carência
    assert sent == [base["id"]]


def test_reconcile_recovers_stale_indexing_base(client: TestClient, sent, db_session) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    sent.clear()
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_status = 'indexing', "
                "structured_index_started_at = now() - interval '2 hours' WHERE id = :id"
            ),
            {"id": base["id"]},
        )

    recovered = structured_indexing.reconcile_structured_indexes(db_session)

    assert recovered == 1
    assert sent == [base["id"]]
    row = _base_row(base["id"])
    assert row["structured_index_status"] == "queued"
    assert row["structured_index_started_at"] is None


def test_reconcile_is_bounded_and_scoped_by_company(
    client: TestClient, sent, db_session
) -> None:
    token_a = _signup(client, "a@example.com", "Loja A")
    token_b = _signup(client, "b@example.com", "Loja B")
    bases_a = [_queued_base(client, token_a) for _ in range(3)]
    base_b = _queued_base(client, token_b)
    sent.clear()
    later = datetime.now(UTC) + timedelta(seconds=10_000)
    company_b = db_session.scalar(
        select(KnowledgeBase.company_id).where(KnowledgeBase.id == uuid.UUID(base_b["id"]))
    )

    scoped = structured_indexing.reconcile_structured_indexes(
        db_session, company_id=company_b, now=later
    )
    bounded = structured_indexing.reconcile_structured_indexes(db_session, now=later, limit=2)

    assert scoped == 1
    assert sent[0] == base_b["id"]
    assert bounded == 2
    assert set(sent[1:]) <= {base["id"] for base in bases_a}


def test_reading_bases_repairs_orphans_of_the_company(
    client: TestClient, sent, monkeypatch
) -> None:
    token = _signup(client)
    base = _queued_base(client, token)
    sent.clear()
    monkeypatch.setattr(get_settings(), "structured_index_queued_grace_seconds", 10)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_requested_at = "
                "now() - interval '1 hour' WHERE id = :id"
            ),
            {"id": base["id"]},
        )

    listed = client.get("/api/v1/knowledge/bases", headers=_auth(token))

    assert listed.status_code == 200
    assert sent == [base["id"]]


def test_job_end_sweeps_other_orphans(client: TestClient, sent, monkeypatch) -> None:
    token = _signup(client)
    orphan = _queued_base(client, token)
    target = _queued_base(client, token)
    sent.clear()
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_requested_at = "
                "now() - interval '1 day' WHERE id = :id"
            ),
            {"id": orphan["id"]},
        )
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", CountingEmbeddings)

    tasks.index_structured_knowledge_base.fn(target["id"])

    assert sent == [orphan["id"]]
    assert _base_row(target["id"])["structured_index_status"] == "ready"


@pytest.mark.no_db
def test_worker_boot_triggers_recovery_sweep(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        tasks.reconcile_structured_indexes, "send", lambda: calls.append("sweep")
    )

    tasks.StructuredIndexRecovery().after_worker_boot(broker=None, worker=None)

    assert calls == ["sweep"]


# --- R1-F2: content_version sem lost update --------------------------------


def _primary_with_stale_session(client: TestClient, token: str):
    """Base principal carregada numa sessão paralela antes de outra mudança."""
    from app.companies.models import Company
    from app.core.database import SessionLocal

    client.put(
        "/api/v1/companies/me/profile", json={"public_name": "Loja"}, headers=_auth(token)
    )
    primary = client.post("/api/v1/knowledge/bases/primary", headers=_auth(token))
    assert primary.status_code in (200, 201), primary.text
    base = primary.json()
    stale = SessionLocal()
    company = stale.get(Company, uuid.UUID(base["company_id"]))
    loaded = stale.get(KnowledgeBase, uuid.UUID(base["id"]))
    # Referência forte: o mapa de identidade da sessão guarda o objeto lido.
    stale.info["r1_loaded_base"] = loaded
    return base, stale, company, loaded.content_version


def _profile_change(stale, company, name: str) -> None:
    from app.companies import profile as company_profile
    from app.companies.schemas import CompanyProfileUpdate

    company_profile.update_profile(stale, company, CompanyProfileUpdate(public_name=name))


def test_concurrent_profile_and_faq_changes_both_advance_version(
    client: TestClient, sent
) -> None:
    token = _signup(client)
    other_token = _signup(client, "b@example.com", "Loja B")
    other = client.post("/api/v1/knowledge/bases/primary", headers=_auth(other_token)).json()
    base, stale, company, initial = _primary_with_stale_session(client, token)
    try:
        # Alteração A (FAQ) comita enquanto B já tinha lido a versão N.
        created = client.post(
            f"/api/v1/knowledge/bases/{base['id']}/faqs",
            json={"question": "Tem Wi-Fi?", "answer": "Sim."},
            headers=_auth(token),
        )
        assert created.status_code == 201
        # Alteração B (Perfil) parte da versão N lida antes.
        _profile_change(stale, company, "Loja Concorrente")
    finally:
        stale.close()

    assert _base_row(base["id"])["content_version"] == initial + 2
    assert _base_row(other["id"])["content_version"] == other["content_version"]


def test_job_does_not_end_ready_when_concurrent_change_lands_during_embedding(
    client: TestClient, sent, monkeypatch
) -> None:
    token = _signup(client)
    base, stale, company, _initial = _primary_with_stale_session(client, token)
    try:
        client.post(
            f"/api/v1/knowledge/bases/{base['id']}/faqs",
            json={"question": "Tem Wi-Fi?", "answer": "Sim."},
            headers=_auth(token),
        )
        sent.clear()
        started_version = _base_row(base["id"])["content_version"]
        provider = CountingEmbeddings(
            on_embed=lambda: _profile_change(stale, company, "Mudou durante o embedding")
        )
        monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)

        structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(base["id"]))
    finally:
        stale.close()

    row = _base_row(base["id"])
    assert row["content_version"] == started_version + 1
    assert row["structured_index_version"] == started_version
    assert row["structured_index_status"] == "queued"
    assert sent == [base["id"]]
