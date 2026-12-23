"""Chunks, pgvector, indexação Ollama e retrieval filtrado pelo Agent."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.ai import retrieval
from app.companies.models import User
from app.core.config import Settings
from app.core.database import engine
from app.documents import indexing, processing, service
from app.documents.storage import LocalDocumentStorage
from app.knowledge import structured_indexing
from app.knowledge.models import KnowledgeBase, StructuredKnowledgeIndexStatus


class FakeEmbeddingProvider:
    def __init__(self, *, invalid_dimensions: bool = False) -> None:
        self.invalid_dimensions = invalid_dimensions

    def embed(self, inputs):
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        dimensions = 12 if self.invalid_dimensions else 768
        vectors = []
        for value in values:
            vector = [0.0] * dimensions
            if "caneca" in value.casefold():
                vector[0] = 1.0
            else:
                vector[1] = 1.0
            vectors.append(vector)
        return vectors


class SemanticParkingEmbeddingProvider:
    def embed(self, inputs):
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        vectors = []
        for value in values:
            folded = value.casefold()
            vector = [0.0] * 768
            if any(term in folded for term in ("automóvel", "automovel", "vagas", "rotativas")):
                vector[0] = 1.0
            else:
                vector[1] = 1.0
            vectors.append(vector)
        return vectors


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str, company: str) -> dict:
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
    return response.json()


def _base_and_agent(client: TestClient, token: str) -> tuple[dict, dict]:
    base = client.post(
        "/api/v1/knowledge/bases",
        json={"name": "Catálogo"},
        headers=_auth(token),
    ).json()
    channel = client.post(
        "/api/v1/channels",
        json={"type": "instagram", "name": "Instagram"},
        headers=_auth(token),
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": "Vendedor",
            "objective": "Atender clientes.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
        },
        headers=_auth(token),
    ).json()
    associated = client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": [base["id"]]},
        headers=_auth(token),
    )
    assert associated.status_code == 200
    return base, agent


@pytest.fixture(autouse=True)
def isolated_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> LocalDocumentStorage:
    storage = LocalDocumentStorage(tmp_path)
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr(service, "get_document_storage", lambda: storage)
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    monkeypatch.setattr(service, "dispatch_indexing", lambda _: None)
    monkeypatch.setattr(indexing, "get_embedding_provider", lambda: fake)
    monkeypatch.setattr(retrieval, "get_embedding_provider", lambda: fake)
    return storage


def _ready_document(client: TestClient, token: str, base_id: str) -> dict:
    rows = ["nome,descricao", "Caneca,Caneca especial de ceramica"]
    rows.extend(f"Camiseta {index},Produto de vestuario" for index in range(1, 25))
    uploaded = client.post(
        f"/api/v1/knowledge/bases/{base_id}/documents",
        files={"file": ("catalogo.csv", "\n".join(rows).encode(), "text/csv")},
        headers=_auth(token),
    )
    assert uploaded.status_code == 201
    document = uploaded.json()
    assert client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(token),
    ).status_code == 202
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True
    return document


def _index_document(client: TestClient, token: str, document_id: str) -> None:
    queued = client.post(
        f"/api/v1/knowledge/documents/{document_id}/index",
        headers=_auth(token),
    )
    assert queued.status_code == 202
    assert indexing.index_document_by_id(uuid.UUID(document_id)) is True


def test_upstash_url_has_priority_over_local_redis() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        redis_url="redis://localhost:6379/0",
        upstash_redis_url="rediss://default:secret@example.upstash.io:6379",
        jwt_secret_key="test",
    )
    assert settings.effective_redis_url.startswith("rediss://")
    settings.upstash_redis_url = ""
    assert settings.effective_redis_url == "redis://localhost:6379/0"


def test_indexing_persists_chunks_and_vector_extension(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    base, _agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])

    _index_document(client, token, document["id"])

    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["index_status"] == "ready"
    assert fetched["index_attempts"] == 1
    assert fetched["indexed_at"] is not None
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM document_chunks WHERE document_id = :id"),
            {"id": document["id"]},
        ).scalar_one() == 2
        assert connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one() == "0.8.4"
        assert connection.execute(
            text(
                "SELECT count(*) FROM pg_indexes "
                "WHERE indexname = 'ix_document_chunks_embedding_hnsw'"
            )
        ).scalar_one() == 1


def test_retrieval_uses_only_bases_associated_with_agent(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    base, agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    _index_document(client, token, document["id"])

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/knowledge-search",
        json={"query": "Qual o preço da caneca?", "limit": 5},
        headers=_auth(token),
    )

    assert response.status_code == 200
    results = response.json()
    assert len(results) == 2
    assert "Caneca especial" in results[0]["content"]
    assert results[0]["score"] > results[1]["score"]
    assert results[0]["document_id"] == document["id"]
    assert results[0]["knowledge_base_id"] == base["id"]

    client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": []},
        headers=_auth(token),
    )
    empty = client.post(
        f"/api/v1/ai/agents/{agent['id']}/knowledge-search",
        json={"query": "caneca"},
        headers=_auth(token),
    )
    assert empty.status_code == 200
    assert empty.json() == []


def test_archived_document_is_excluded_and_tenant_isolated(client: TestClient) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    token_a = signup_a["access_token"]
    base_a, agent_a = _base_and_agent(client, token_a)
    document = _ready_document(client, token_a, base_a["id"])
    _index_document(client, token_a, document["id"])
    signup_b = _signup(client, "b@example.com", "Loja B")

    assert client.post(
        f"/api/v1/ai/agents/{agent_a['id']}/knowledge-search",
        json={"query": "caneca"},
        headers=_auth(signup_b["access_token"]),
    ).status_code == 404
    client.patch(
        f"/api/v1/knowledge/documents/{document['id']}/archive",
        headers=_auth(token_a),
    )
    response = client.post(
        f"/api/v1/ai/agents/{agent_a['id']}/knowledge-search",
        json={"query": "caneca"},
        headers=_auth(token_a),
    )
    assert response.status_code == 200
    assert response.json() == []


def test_invalid_embedding_dimension_fails_and_cleans_chunks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    base, _agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    monkeypatch.setattr(
        indexing,
        "get_embedding_provider",
        lambda: FakeEmbeddingProvider(invalid_dimensions=True),
    )
    queued = client.post(
        f"/api/v1/knowledge/documents/{document['id']}/index",
        headers=_auth(token),
    )
    assert queued.status_code == 202

    assert indexing.index_document_by_id(uuid.UUID(document["id"])) is False

    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["index_status"] == "failed"
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM document_chunks WHERE document_id = :id"),
            {"id": document["id"]},
        ).scalar_one() == 0


def test_reprocessing_invalidates_existing_vector_index(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    base, _agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    _index_document(client, token, document["id"])

    assert client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(token),
    ).status_code == 202
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True

    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["index_status"] == "pending"
    with engine.begin() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM document_chunks WHERE document_id = :id"),
            {"id": document["id"]},
        ).scalar_one() == 0


def test_structured_knowledge_semantic_index_expands_faq_retrieval(
    client: TestClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    base, agent = _base_and_agent(client, token)
    response = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "Como funciona o acesso ao local?",
            "answer": "Temos duas vagas rotativas na frente da loja.",
        },
        headers=_auth(token),
    )
    assert response.status_code == 201
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    assert user is not None
    provider = SemanticParkingEmbeddingProvider()
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", lambda: provider)

    indexed = structured_indexing.index_structured_knowledge_base(
        db_session, user.company, uuid.UUID(base["id"])
    )
    assert indexed.indexed == 1
    db_session.expire_all()
    indexed_base = db_session.get(KnowledgeBase, uuid.UUID(base["id"]))
    assert indexed_base is not None
    assert indexed_base.structured_index_status == StructuredKnowledgeIndexStatus.READY
    assert indexed_base.structured_index_version == indexed_base.content_version
    assert indexed_base.structured_indexed_at is not None

    result = retrieval.search_structured_knowledge(
        db_session,
        user.company,
        uuid.UUID(agent["id"]),
        "Vou de automóvel, consigo parar perto?",
        limit=5,
    )

    assert result.evidence
    assert result.evidence[0].title == "Como funciona o acesso ao local?"


# --- Busca unificada (spec 0005 §3) -----------------------------------------


class _FailingEmbeddingProvider:
    def embed(self, _inputs):
        raise RuntimeError("embedding fora do ar")


def _agent_and_company(db_session, agent_id: str):
    from app.agents.models import Agent

    agent = db_session.get(Agent, uuid.UUID(agent_id))
    user = db_session.scalar(select(User).where(User.company_id == agent.company_id))
    return agent, user.company


def test_search_knowledge_merges_documents_even_with_weak_faq(
    client: TestClient, db_session
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base, agent_data = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    _index_document(client, token, document["id"])
    assert client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Qual o prazo da caneca?", "answer": "Cinco dias úteis."},
        headers=_auth(token),
    ).status_code == 201
    agent, company = _agent_and_company(db_session, agent_data["id"])

    result = retrieval.search_knowledge(
        db_session, company, agent, "quero uma caneca personalizada", limit=10
    )

    kinds = [source.kind.value for source in result.sources]
    assert "faq" in kinds
    assert "document" in kinds
    assert result.warnings == []


def test_policy_wins_tie_against_faq(client: TestClient, db_session) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base, agent_data = _base_and_agent(client, token)
    assert client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Troca", "answer": "Troca em 7 dias."},
        headers=_auth(token),
    ).status_code == 201
    assert client.post(
        f"/api/v1/knowledge/bases/{base['id']}/policies",
        json={"title": "Troca", "content": "Troca em 7 dias.", "priority": 10},
        headers=_auth(token),
    ).status_code == 201
    agent, company = _agent_and_company(db_session, agent_data["id"])

    result = retrieval.search_knowledge(db_session, company, agent, "troca", limit=10)

    assert [source.kind.value for source in result.sources[:2]] == ["policy", "faq"]
    assert result.sources[0].score == result.sources[1].score


def test_embedding_failure_degrades_to_lexical_with_warning(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base, agent_data = _base_and_agent(client, token)
    assert client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Tem estacionamento?", "answer": "Sim, na rua."},
        headers=_auth(token),
    ).status_code == 201
    agent, company = _agent_and_company(db_session, agent_data["id"])
    monkeypatch.setattr(retrieval, "get_embedding_provider", _FailingEmbeddingProvider)

    result = retrieval.search_knowledge(
        db_session, company, agent, "Vocês têm estacionamento?", limit=10
    )

    assert result.warnings == ["retrieval_degraded"]
    assert [source.title for source in result.sources] == ["Tem estacionamento?"]


def test_embedding_failure_without_lexical_raises(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    _base, agent_data = _base_and_agent(client, token)
    agent, company = _agent_and_company(db_session, agent_data["id"])
    monkeypatch.setattr(retrieval, "get_embedding_provider", _FailingEmbeddingProvider)

    with pytest.raises(retrieval.RetrievalUnavailableError):
        retrieval.search_knowledge(db_session, company, agent, "Aceitam cripto?", limit=10)


def test_failed_reindex_preserves_existing_chunks_and_search(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    token = _signup(client, "reindex@example.com", "Loja A")["access_token"]
    base, agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    _index_document(client, token, document["id"])

    def chunk_ids():
        with engine.begin() as connection:
            return connection.execute(
                text("SELECT id FROM document_chunks WHERE document_id = :id ORDER BY id"),
                {"id": document["id"]},
            ).scalars().all()

    original = chunk_ids()
    assert original
    monkeypatch.setattr(get_settings(), "embedding_batch_size", 1)

    class FailOnSecondBatch(FakeEmbeddingProvider):
        calls = 0

        def embed(self, inputs):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("synthetic provider failure")
            return super().embed(inputs)

    provider = FailOnSecondBatch()
    monkeypatch.setattr(indexing, "get_embedding_provider", lambda: provider)
    queued = client.post(
        f"/api/v1/knowledge/documents/{document['id']}/index",
        headers=_auth(token),
    )
    assert queued.status_code == 202
    assert indexing.index_document_by_id(uuid.UUID(document["id"])) is False
    assert provider.calls == 2
    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["index_status"] == "ready"
    assert fetched["index_error_message"]
    assert chunk_ids() == original
    found = client.post(
        f"/api/v1/ai/agents/{agent['id']}/knowledge-search",
        json={"query": "caneca"}, headers=_auth(token),
    )
    assert found.status_code == 200 and found.json()
