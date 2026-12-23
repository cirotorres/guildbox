"""Identidade do espaço vetorial (spec 0010, T04 / D06).

Vetores de modelos diferentes nunca são comparados, mesmo com a mesma
dimensão. A troca de modelo deixa o índice antigo fora da busca semântica (a
lexical continua) até a reindexação controlada, que restaura a recuperação.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai import retrieval
from app.companies.models import User
from app.core.config import Settings, get_settings
from app.documents import indexing, service
from app.documents.models import Document
from app.documents.storage import LocalDocumentStorage
from app.knowledge import catalog_lookup, structured_indexing
from app.knowledge.models import StructuredKnowledgeEmbedding
from tests.test_catalog_lookup import barbershop  # noqa: F401 - fixture
from tests.test_vector_retrieval import (
    FakeEmbeddingProvider,
    SemanticParkingEmbeddingProvider,
    _auth,
    _base_and_agent,
    _index_document,
    _ready_document,
    _signup,
)

MODEL_A = "embed-space-a"
MODEL_B = "embed-space-b"


def _use_model(monkeypatch: pytest.MonkeyPatch, model: str) -> None:
    monkeypatch.setattr(get_settings(), "ollama_embedding_model", model)


@pytest.mark.no_db
def test_embedding_space_identity_is_backward_compatible_for_ollama() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://u@/db?host=/tmp",
        redis_url="redis://127.0.0.1:6379/0",
        jwt_secret_key="x",
        embedding_provider="ollama",
        ollama_embedding_model="embeddinggemma",
        embedding_legacy_space=True,
    )
    # Opt-in explícito, após confirmar a identidade histórica dos pesos.
    assert settings.embedding_space == "embeddinggemma"


def test_structured_vectors_from_another_model_are_not_searched_until_reindexed(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base, agent = _base_and_agent(client, token)
    assert client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "Como funciona o acesso ao local?",
            "answer": "Temos duas vagas rotativas na frente da loja.",
        },
        headers=_auth(token),
    ).status_code == 201
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))
    provider = SemanticParkingEmbeddingProvider()
    monkeypatch.setattr(structured_indexing, "get_embedding_provider", lambda: provider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", lambda: provider)
    query = "Vou de automóvel, consigo parar perto?"

    _use_model(monkeypatch, MODEL_A)
    structured_indexing.index_structured_knowledge_base(
        db_session, user.company, uuid.UUID(base["id"])
    )
    rows = db_session.scalars(select(StructuredKnowledgeEmbedding)).all()
    assert {row.embedding_model for row in rows} == {get_settings().embedding_space}
    found = retrieval.search_structured_knowledge(
        db_session, user.company, uuid.UUID(agent["id"]), query, limit=5
    )
    assert [item.title for item in found.evidence] == ["Como funciona o acesso ao local?"]

    _use_model(monkeypatch, MODEL_B)
    stale = retrieval.search_structured_knowledge(
        db_session, user.company, uuid.UUID(agent["id"]), query, limit=5
    )
    assert stale.evidence == []

    structured_indexing.index_structured_knowledge_base(
        db_session, user.company, uuid.UUID(base["id"])
    )
    db_session.expire_all()
    rows = db_session.scalars(select(StructuredKnowledgeEmbedding)).all()
    assert {row.embedding_model for row in rows} == {get_settings().embedding_space}
    recovered = retrieval.search_structured_knowledge(
        db_session, user.company, uuid.UUID(agent["id"]), query, limit=5
    )
    assert [item.title for item in recovered.evidence] == ["Como funciona o acesso ao local?"]


def test_document_chunks_from_another_model_are_not_searched_until_reindexed(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    storage = LocalDocumentStorage(tmp_path)
    fake = FakeEmbeddingProvider()
    monkeypatch.setattr(service, "get_document_storage", lambda: storage)
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    monkeypatch.setattr(service, "dispatch_indexing", lambda _: None)
    monkeypatch.setattr(indexing, "get_embedding_provider", lambda: fake)
    monkeypatch.setattr(retrieval, "get_embedding_provider", lambda: fake)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base, agent = _base_and_agent(client, token)
    document = _ready_document(client, token, base["id"])
    user = db_session.scalar(select(User).where(User.email == "owner@example.com"))

    def search() -> list:
        return retrieval.search_documents(
            db_session, user.company, uuid.UUID(agent["id"]), "caneca", limit=5
        )

    _use_model(monkeypatch, MODEL_A)
    _index_document(client, token, document["id"])
    assert search()

    _use_model(monkeypatch, MODEL_B)
    assert search() == []

    _index_document(client, token, document["id"])
    db_session.expire_all()
    indexed = db_session.get(Document, uuid.UUID(document["id"]))
    assert indexed.embedding_model == get_settings().embedding_space
    assert search()


def test_catalog_embedding_scores_ignore_vectors_from_another_model(
    barbershop, db_session, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    company = barbershop["company"]
    ids = [uuid.UUID(value) for value in barbershop["ids"].values()]
    _use_model(monkeypatch, MODEL_A)
    structured_indexing.index_structured_knowledge_base(
        db_session, company, uuid.UUID(barbershop["base"]["id"])
    )
    assert catalog_lookup._embedding_scores(db_session, company, ids, "corte")

    _use_model(monkeypatch, MODEL_B)
    assert catalog_lookup._embedding_scores(db_session, company, ids, "corte") == {}
