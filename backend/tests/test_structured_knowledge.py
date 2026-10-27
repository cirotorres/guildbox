"""Políticas e FAQ estruturadas dentro das Knowledge Bases."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import engine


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


def _create_base(client: TestClient, token: str, name: str = "Geral") -> dict:
    response = client.post(
        "/api/v1/knowledge/bases",
        json={"name": name, "description": "Conhecimento da empresa."},
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _create_policy(
    client: TestClient,
    token: str,
    base_id: str,
    *,
    title: str = "Cancelamento",
    content: str = "Cancelamentos com 24h de antecedência não têm custo.",
    priority: int = 100,
):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/policies",
        json={
            "title": title,
            "content": content,
            "category": "cancellation",
            "priority": priority,
        },
        headers=_auth(token),
    )


def _create_faq(
    client: TestClient,
    token: str,
    base_id: str,
    *,
    question: str = "Qual é o horário de atendimento?",
    answer: str = "Atendemos de segunda a sexta, das 8h às 18h.",
):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/faqs",
        json={"question": question, "answer": answer},
        headers=_auth(token),
    )


def _invite_operator(client: TestClient, owner_token: str) -> str:
    email = "operator@example.com"
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    with engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": invitation_token,
            "name": "Operador",
            "password": "operatorpass",
        },
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def _base(client: TestClient, token: str, base_id: str) -> dict:
    return client.get(
        f"/api/v1/knowledge/bases/{base_id}", headers=_auth(token)
    ).json()


def test_owner_creates_lists_and_updates_ordered_policies(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    assert knowledge_base["content_version"] == 1

    lower_priority = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="Política secundária",
        priority=200,
    )
    higher_priority = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="Política principal",
        content="Reagendamentos são aceitos com 12h de antecedência.",
        priority=10,
    )
    assert lower_priority.status_code == higher_priority.status_code == 201
    assert _base(client, token, knowledge_base["id"])["content_version"] == 3

    listed = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert [item["title"] for item in listed.json()] == [
        "Política principal",
        "Política secundária",
    ]

    updated = client.patch(
        f"/api/v1/knowledge/policies/{higher_priority.json()['id']}",
        json={"content": "Reagendamentos e trocas de horário com 12h de antecedência."},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert "trocas" in updated.json()["content"]
    assert _base(client, token, knowledge_base["id"])["content_version"] == 4


def test_no_op_update_does_not_increment_content_version(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    policy = _create_policy(client, token, knowledge_base["id"]).json()
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2

    response = client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"title": policy["title"], "priority": policy["priority"]},
        headers=_auth(token),
    )
    assert response.status_code == 200
    assert _base(client, token, knowledge_base["id"])["content_version"] == 2


def test_owner_creates_lists_and_updates_faq(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    faq = _create_faq(client, token, knowledge_base["id"])
    assert faq.status_code == 201
    assert faq.json()["status"] == "active"

    fetched = client.get(
        f"/api/v1/knowledge/faqs/{faq.json()['id']}", headers=_auth(token)
    )
    assert fetched.status_code == 200
    updated = client.patch(
        f"/api/v1/knowledge/faqs/{faq.json()['id']}",
        json={"answer": "Atendemos nos dias úteis, das 8h às 18h."},
        headers=_auth(token),
    )
    assert updated.status_code == 200
    assert updated.json()["answer"].startswith("Atendemos nos dias úteis")
    assert len(client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json()) == 1


def test_categories_remain_separate(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    _create_policy(client, token, knowledge_base["id"])
    _create_faq(client, token, knowledge_base["id"])

    policies = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(token),
    ).json()
    faqs = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json()
    assert len(policies) == len(faqs) == 1
    assert "content" in policies[0] and "question" not in policies[0]
    assert "question" in faqs[0] and "content" not in faqs[0]


def test_archived_items_are_filtered_and_can_be_restored(
    client: TestClient,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    faq = _create_faq(client, token, knowledge_base["id"]).json()

    archived = client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200
    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs",
        headers=_auth(token),
    ).json() == []
    including_archived = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/faqs?include_archived=true",
        headers=_auth(token),
    ).json()
    assert including_archived[0]["status"] == "archived"

    restored = client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"status": "active"},
        headers=_auth(token),
    )
    assert restored.status_code == 200


def test_operator_can_read_but_cannot_mutate_content(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    knowledge_base = _create_base(client, owner_token)
    policy = _create_policy(client, owner_token, knowledge_base["id"]).json()
    operator_token = _invite_operator(client, owner_token)

    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/policies",
        headers=_auth(operator_token),
    ).status_code == 200
    assert _create_faq(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert _create_policy(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"priority": 1},
        headers=_auth(operator_token),
    ).status_code == 403


def test_structured_knowledge_is_isolated_between_companies(
    client: TestClient,
) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    signup_b = _signup(client, "b@example.com", "Loja B")
    token_a = signup_a["access_token"]
    token_b = signup_b["access_token"]
    base_a = _create_base(client, token_a)
    policy_a = _create_policy(client, token_a, base_a["id"]).json()

    assert client.get(
        f"/api/v1/knowledge/policies/{policy_a['id']}", headers=_auth(token_b)
    ).status_code == 404
    assert client.get(
        f"/api/v1/knowledge/bases/{base_a['id']}/policies", headers=_auth(token_b)
    ).status_code == 404
    assert _create_faq(client, token_b, base_a["id"]).status_code == 404


def test_archived_base_rejects_content_mutations(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    policy = _create_policy(client, token, knowledge_base["id"]).json()
    archived = client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200

    assert _create_faq(client, token, knowledge_base["id"]).status_code == 409
    assert client.patch(
        f"/api/v1/knowledge/policies/{policy['id']}",
        json={"priority": 5},
        headers=_auth(token),
    ).status_code == 409


def test_structured_content_validation(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    invalid_policy = _create_policy(
        client,
        token,
        knowledge_base["id"],
        title="   ",
        priority=1001,
    )
    assert invalid_policy.status_code == 422
    faq = _create_faq(client, token, knowledge_base["id"]).json()
    assert client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={"answer": None},
        headers=_auth(token),
    ).status_code == 422
    assert client.patch(
        f"/api/v1/knowledge/faqs/{faq['id']}",
        json={},
        headers=_auth(token),
    ).status_code == 422


# --- Perfil e políticas no índice e no retrieval (spec 0003 §1/§2, CA-13) --

PROFILE = {
    "public_name": "Barbearia Vintage",
    "segment": "barbearia",
    "main_offers": ["Corte", "Barba"],
    "address": "Rua das Acácias, 128",
    "reference_point": "Em frente à Praça do Relógio",
    "service_hours": "Segunda a sexta, das 8h às 19h.",
    "payment_methods": ["PIX", "Cartão"],
}


class KeywordEmbeddingProvider:
    """Vetores por palavra-chave: endereço, política de cancelamento e o resto."""

    def embed(self, inputs):
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        vectors = []
        for value in values:
            folded = value.casefold()
            vector = [0.0] * 768
            if "endereço" in folded or "endereco" in folded or "onde fica" in folded:
                vector[0] = 1.0
            elif "cancel" in folded:
                vector[1] = 1.0
            else:
                vector[2] = 1.0
            vectors.append(vector)
        return vectors


def _company(db_session, name: str = "Loja A"):
    from sqlalchemy import select

    from app.companies.models import Company

    return db_session.scalar(select(Company).where(Company.name == name))


def _agent_for(client: TestClient, token: str, base_ids: list[str], **fields) -> dict:
    channel = client.post(
        "/api/v1/channels", json={"type": "instagram", "name": "Instagram"}, headers=_auth(token)
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={
            "channel_id": channel["id"],
            "name": "Atendente",
            "objective": "Atender.",
            "personality": "Prestativo.",
            "communication_tone": "Profissional",
            **fields,
        },
        headers=_auth(token),
    ).json()
    assert client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": base_ids},
        headers=_auth(token),
    ).status_code == 200
    return agent


def _primary_with_profile(client: TestClient, token: str, profile: dict = PROFILE) -> dict:
    primary = _create_base(client, token, "Conhecimento principal")
    assert client.patch(
        f"/api/v1/knowledge/bases/{primary['id']}",
        json={"is_primary": True},
        headers=_auth(token),
    ).status_code == 200
    assert client.put(
        "/api/v1/companies/me/profile", json=profile, headers=_auth(token)
    ).status_code == 200
    return primary


def _index(client: TestClient, token: str, base_id: str) -> dict:
    response = client.post(
        f"/api/v1/knowledge/bases/{base_id}/structured-index", headers=_auth(token)
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_index_primary_base_generates_profile_sources(client: TestClient, monkeypatch) -> None:
    from app.knowledge import structured_indexing

    monkeypatch.setattr(structured_indexing, "get_embedding_provider", KeywordEmbeddingProvider)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    primary = _primary_with_profile(client, token)
    secondary = _create_base(client, token, "Secundária")
    _create_policy(client, token, primary["id"])
    _create_faq(client, token, primary["id"])
    _create_faq(client, token, secondary["id"])

    assert _index(client, token, primary["id"])["indexed"] == 6
    assert _index(client, token, secondary["id"])["indexed"] == 1

    with engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT e.kind, e.title, e.knowledge_id IS NULL AS no_knowledge, kb.name "
                "FROM structured_knowledge_embeddings e "
                "JOIN knowledge_bases kb ON kb.id = e.knowledge_base_id ORDER BY e.title"
            )
        ).mappings().all()
    profile_rows = [row for row in rows if row["kind"] == "company_profile"]
    assert [row["title"] for row in profile_rows] == [
        "Perfil da empresa: atendimento",
        "Perfil da empresa: identidade",
        "Perfil da empresa: localização",
        "Perfil da empresa: pagamento",
    ]
    assert all(
        row["no_knowledge"] and row["name"] == "Conhecimento principal" for row in profile_rows
    )
    assert [row["kind"] for row in rows].count("policy") == 1


def test_index_skips_empty_profile_sections(client: TestClient, monkeypatch) -> None:
    from app.knowledge import structured_indexing

    monkeypatch.setattr(structured_indexing, "get_embedding_provider", KeywordEmbeddingProvider)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    primary = _primary_with_profile(client, token, {"public_name": "Loja A"})

    assert _index(client, token, primary["id"])["indexed"] == 1


def test_structured_search_returns_policies_as_evidence(
    client: TestClient, db_session, monkeypatch
) -> None:
    from app.ai import retrieval
    from app.knowledge import structured_indexing

    monkeypatch.setattr(structured_indexing, "get_embedding_provider", KeywordEmbeddingProvider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", KeywordEmbeddingProvider)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base = _create_base(client, token)
    _create_policy(client, token, base["id"])
    agent = _agent_for(client, token, [base["id"]])
    _index(client, token, base["id"])

    result = retrieval.search_structured_knowledge(
        db_session, _company(db_session), agent["id"], "Posso cancelar?", limit=5
    )

    # Spec 0005 §3: políticas são dados do turno, não um bloco de regras.
    policies = [source for source in result.evidence if source.kind.value == "policy"]
    assert [source.title for source in policies] == ["Cancelamento"]
    assert not hasattr(result, "rules")


def test_profile_sources_reach_agent_not_linked_to_primary_base(
    client: TestClient, db_session, monkeypatch
) -> None:
    from app.ai import retrieval
    from app.knowledge import structured_indexing

    monkeypatch.setattr(structured_indexing, "get_embedding_provider", KeywordEmbeddingProvider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", KeywordEmbeddingProvider)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    primary = _primary_with_profile(client, token)
    secondary = _create_base(client, token, "Secundária")
    agent = _agent_for(client, token, [secondary["id"]])
    _index(client, token, primary["id"])

    semantic = retrieval.search_structured_knowledge(
        db_session, _company(db_session), agent["id"], "Qual o endereço de vocês?", limit=5
    )

    profile_sources = [s for s in semantic.evidence if s.kind.value == "company_profile"]
    assert profile_sources[0].title == "Perfil da empresa: localização"
    assert "Rua das Acácias, 128" in profile_sources[0].excerpt
    assert profile_sources[0].knowledge_base_name == "Conhecimento principal"


def test_profile_sources_are_found_lexically_before_reindex(
    client: TestClient, db_session
) -> None:
    from app.ai import retrieval

    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    _primary_with_profile(client, token)
    secondary = _create_base(client, token, "Secundária")
    agent = _agent_for(client, token, [secondary["id"]])

    lexical = retrieval.search_structured_knowledge(
        db_session, _company(db_session), agent["id"], "Qual o endereço?", limit=5
    )

    assert lexical.evidence[0].kind.value == "company_profile"
    assert "Endereço: Rua das Acácias, 128" in lexical.evidence[0].excerpt
    # "Me fale sobre a empresa" deixou de depender do reforço institucional:
    # a Ficha vai no system (spec 0005 §4.5), coberto em test_ai_playground.py
    # por test_no_evidence_with_profile_calls_model_with_ficha.


def test_structured_search_hides_excluded_profile_fields(
    client: TestClient, db_session, monkeypatch
) -> None:
    from app.ai import retrieval
    from app.knowledge import structured_indexing

    monkeypatch.setattr(structured_indexing, "get_embedding_provider", KeywordEmbeddingProvider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", KeywordEmbeddingProvider)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    primary = _primary_with_profile(client, token)
    agent = _agent_for(
        client, token, [primary["id"]], profile_excluded_fields=["address", "payment_methods"]
    )
    _index(client, token, primary["id"])

    for query in ("Qual o endereço?", "Onde fica a loja?", "Aceita PIX?"):
        result = retrieval.search_structured_knowledge(
            db_session, _company(db_session), agent["id"], query, limit=10
        )
        excerpts = "\n".join(source.excerpt for source in result.evidence)
        assert "Rua das Acácias" not in excerpts, query
        assert "PIX" not in excerpts, query
        assert "Perfil da empresa: pagamento" not in [s.title for s in result.evidence]
    located = retrieval.search_structured_knowledge(
        db_session, _company(db_session), agent["id"], "Onde fica a loja?", limit=10
    )
    location = [s for s in located.evidence if s.title == "Perfil da empresa: localização"]
    assert location and "Praça do Relógio" in location[0].excerpt


def test_profile_sources_are_isolated_by_company(client: TestClient, db_session) -> None:
    from app.ai import retrieval

    token_a = _signup(client, "a@example.com", "Loja A")["access_token"]
    token_b = _signup(client, "b@example.com", "Loja B")["access_token"]
    _primary_with_profile(client, token_a)
    base_b = _create_base(client, token_b, "Base B")
    agent_b = _agent_for(client, token_b, [base_b["id"]])

    result = retrieval.search_structured_knowledge(
        db_session, _company(db_session, "Loja B"), agent_b["id"], "Qual o endereço?", limit=5
    )

    assert all(source.kind.value != "company_profile" for source in result.evidence)


# --- Endpoint de reindexação (spec 0007 §2, CA-8) ---------------------------


def test_structured_index_endpoint_returns_202_when_auto_enabled(
    client: TestClient, monkeypatch
) -> None:
    from app.core.config import get_settings
    from app.workers import tasks

    sent: list[str] = []
    monkeypatch.setattr(get_settings(), "structured_index_auto_enabled", True)
    monkeypatch.setattr(tasks.index_structured_knowledge_base, "send", sent.append)
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base = _create_base(client, token)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE knowledge_bases SET structured_index_status = 'ready', "
                "structured_index_version = content_version WHERE id = :id"
            ),
            {"id": base["id"]},
        )

    response = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/structured-index", headers=_auth(token)
    )

    assert response.status_code == 202
    assert response.json() == {"status": "queued"}
    assert sent == [base["id"]]
    fetched = _base(client, token, base["id"])
    assert fetched["structured_index_status"] == "queued"
    # Pedido manual força a reconstrução mesmo com a versão em dia.
    assert fetched["structured_index_version"] is None


def test_structured_index_endpoint_runs_sync_when_auto_disabled(
    client: TestClient,
) -> None:
    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base = _create_base(client, token)
    _create_faq(client, token, base["id"])

    response = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/structured-index", headers=_auth(token)
    )

    assert response.status_code == 200
    assert response.json()["indexed"] == 1
    assert _base(client, token, base["id"])["structured_index_status"] == "ready"


# --- Catálogo sem campos operacionais no índice (spec 0006 §3, CA-5) ---------

_OPERATIONAL_LABELS = ("Preço", "Disponibilidade", "Duração", "SKU", "Unidade")


def _catalog_fixture(client: TestClient, token: str, base_id: str) -> None:
    assert client.post(
        f"/api/v1/knowledge/bases/{base_id}/services",
        json={
            "name": "Barba completa",
            "category": "Barba",
            "description": "Toalha quente e navalha.",
            "notes": "Inclui hidratação.",
            "price_mode": "fixed",
            "price_amount": "35.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 30,
            "requires_scheduling": True,
        },
        headers=_auth(token),
    ).status_code == 201
    assert client.post(
        f"/api/v1/knowledge/bases/{base_id}/products",
        json={
            "name": "Pomada para barba",
            "category": "Produtos",
            "price_mode": "fixed",
            "price_amount": "39.90",
            "currency": "BRL",
            "availability": "available",
            "sku": "POM-1",
            "unit": "un",
        },
        headers=_auth(token),
    ).status_code == 201


def test_catalog_drafts_exclude_operational_fields(client: TestClient, db_session) -> None:
    from app.knowledge import structured_indexing

    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base = _create_base(client, token)
    _catalog_fixture(client, token, base["id"])

    _base, drafts = structured_indexing._drafts_for_base(
        db_session, _company(db_session), uuid.UUID(base["id"])
    )

    catalog = {
        draft.title: draft.content for draft in drafts if draft.kind in {"product", "service"}
    }
    assert catalog["Barba completa"] == (
        "Tipo: serviço\nNome: Barba completa\nCategoria: Barba\n"
        "Descrição: Toalha quente e navalha.\nObservações: Inclui hidratação."
    )
    assert catalog["Pomada para barba"] == (
        "Tipo: produto\nNome: Pomada para barba\nCategoria: Produtos"
    )
    for content in catalog.values():
        assert not any(label in content for label in _OPERATIONAL_LABELS)
        assert "35" not in content and "39,90" not in content and "39.90" not in content


def test_lexical_catalog_excerpt_excludes_operational_fields(
    client: TestClient, db_session
) -> None:
    from app.ai import retrieval

    token = _signup(client, "owner@example.com", "Loja A")["access_token"]
    base = _create_base(client, token)
    _catalog_fixture(client, token, base["id"])
    agent = _agent_for(client, token, [base["id"]])

    result = retrieval.search_structured_knowledge(
        db_session, _company(db_session), agent["id"], "barba", limit=10
    )

    catalog = [source for source in result.evidence if source.kind.value in {"product", "service"}]
    assert {source.title for source in catalog} == {"Barba completa", "Pomada para barba"}
    for source in catalog:
        assert not any(label in source.excerpt for label in _OPERATIONAL_LABELS), source.excerpt
