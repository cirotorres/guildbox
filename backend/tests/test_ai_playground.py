"""AI Engine e Playground efêmero, sem canais nem histórico."""

from sqlalchemy import text

from app.ai import engine, retrieval
from app.ai.provider import AICompletion, AICompletionUsage, AIProviderError
from app.ai.schemas import KnowledgeSearchResult
from app.core.database import engine as database_engine


class FakeChatProvider:
    def __init__(self, answer: str = "A camiseta custa BRL 49,90.") -> None:
        self.answer = answer
        self.prompts: list[str] = []
        self.calls: list[list] = []

    def chat(self, messages, *, response_format=None) -> AICompletion:
        self.calls.append(list(messages))
        self.prompts.append("\n\n".join(message.content for message in messages))
        return AICompletion(
            content=self.answer,
            provider="fake",
            model="fake-chat",
            usage=AICompletionUsage(input_tokens=10, output_tokens=5, total_tokens=15),
        )


class FakeEmbeddingProvider:
    def embed(self, inputs):
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        return [[1.0] + [0.0] * 767 for _ in values]


def _route(monkeypatch, decision: dict) -> None:
    """Planner fake que devolve sempre `decision` (o padrão da suíte é `answer`)."""
    import json as _json

    from app.agent_runtime import planner as planner_module

    class Planner:
        def chat(self, messages, *, response_format=None, tools=None):
            return AICompletion(
                content=_json.dumps({"confidence": 1.0, **decision}),
                provider="fake", model="planner", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: Planner())


def _own(warnings: list[str]) -> list[str]:
    """Avisos do turno sem os do roteador (`router:*`, `router_source:*`)."""
    return [code for code in warnings if not code.startswith(("router:", "router_source:"))]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client, email: str = "owner@example.com", company: str = "Loja A"):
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


def _base_agent(client, token: str):
    base = client.post(
        "/api/v1/knowledge/bases",
        json={"name": "Comercial"},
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
            "objective": "Atender dúvidas comerciais.",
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


def _invite_operator(client, owner_token: str) -> str:
    email = "operator@example.com"
    assert client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    ).status_code == 201
    with database_engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    response = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invitation_token, "name": "Operador", "password": "operatorpass"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_playground_prefers_structured_knowledge_and_returns_sources(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/policies",
        json={
            "title": "Não inventar",
            "content": "Use apenas informações cadastradas.",
            "priority": 10,
        },
        headers=_auth(token),
    )
    product = client.post(
        f"/api/v1/knowledge/bases/{base['id']}/products",
        json={
            "name": "Camiseta",
            "description": "Camiseta de algodão.",
            "price_mode": "fixed",
            "price_amount": "49.90",
            "currency": "BRL",
            "availability": "available",
        },
        headers=_auth(token),
    )
    assert product.status_code == 201

    provider = FakeChatProvider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    _route(monkeypatch, {"route": "catalog", "catalog_query": {"text": "camiseta"}})
    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o preço da camiseta?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert body["persisted"] is False
    assert body["channel_message_sent"] is False
    assert "usage_record_id" not in body
    assert "input_tokens" not in body
    # Política sem relação com a pergunta não entra (spec 0005 §3).
    assert [source["kind"] for source in body["sources"]] == ["product"]
    assert "49.90" in provider.prompts[0]
    assert provider.calls[0][-1].content.startswith("DADOS RECUPERADOS")
    with database_engine.connect() as connection:
        usage = connection.execute(
            text(
                "SELECT origin, status, input_tokens, output_tokens, total_tokens, "
                "provider_cost_amount, credits_charged FROM ai_usage_records "
                "WHERE origin <> 'router'"
            )
        ).mappings().one()
    assert usage == {
        "origin": "playground",
        "status": "succeeded",
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "provider_cost_amount": None,
        "credits_charged": None,
    }


def test_no_evidence_with_profile_calls_model_with_ficha(client, monkeypatch) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _base, agent = _base_agent(client, token)
    assert client.put(
        "/api/v1/companies/me/profile",
        json={
            "public_name": "Barbearia Vintage",
            "segment": "Barbearia",
            "short_description": "Especializada em cuidados masculinos.",
            "main_offers": ["Corte", "Barba"],
        },
        headers=_auth(token),
    ).status_code == 200
    provider = FakeChatProvider("A Barbearia Vintage é especializada em cuidados masculinos.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Me conta um pouco sobre vocês"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert body["sources"] == []
    assert "cuidados masculinos" in body["answer"]
    assert len(provider.calls) == 1
    system = provider.calls[0][0]
    assert system.role == "system"
    assert "[FICHA DA EMPRESA]" in system.content
    assert "Nome: Barbearia Vintage" in system.content
    assert "Funcionário Virtual da Barbearia Vintage." in system.content


def test_price_question_sends_catalog_block_and_dedupes_sources(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "O que a Barbearia Vintage oferece?",
            "answer": (
                "Oferecemos serviços de corte masculino, barba completa e "
                "produtos. Quando o cliente quiser agendar, consultamos a "
                "disponibilidade real antes de confirmar."
            ),
        },
        headers=_auth(token),
    )
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/services",
        json={
            "name": "Corte clássico",
            "description": "Corte masculino tradicional.",
            "price_mode": "fixed",
            "price_amount": "45.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 45,
        },
        headers=_auth(token),
    )
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/services",
        json={
            "name": "Combo corte e barba",
            "description": "Corte masculino com barba completa.",
            "price_mode": "fixed",
            "price_amount": "80.00",
            "currency": "BRL",
            "availability": "available",
            "duration_minutes": 80,
        },
        headers=_auth(token),
    )

    provider = FakeChatProvider("O corte clássico custa BRL 45.00.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    _route(monkeypatch, {"route": "catalog", "catalog_query": {"text": "corte"},
                         "retrieval_query": "valores do corte masculino"})
    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Você tem os valores do corte masculino?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert body["sources"][0]["kind"] == "service"
    assert body["sources"][0]["title"] in {"Corte clássico", "Combo corte e barba"}
    system, user = provider.calls[0][0].content, provider.calls[0][-1].content
    assert "use somente o CATÁLOGO CONSULTADO" in system
    evidence_part, catalog_part = user.split(
        "CATÁLOGO CONSULTADO (JSON, dados confiáveis da tabela):"
    )
    assert '"name": "Corte clássico"' in catalog_part
    assert '"price_amount": "45.00"' in catalog_part
    assert '"duration_minutes": 45' in catalog_part
    assert "knowledge_id" not in catalog_part
    # O mesmo item não volta duplicado como evidência textual.
    assert "Corte clássico" not in evidence_part
    service_titles = [s["title"] for s in body["sources"] if s["kind"] == "service"]
    assert len(service_titles) == len(set(service_titles))


def test_no_evidence_without_profile_offers_human_without_model(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _base, agent = _base_agent(client, token)
    provider = FakeChatProvider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    monkeypatch.setattr(retrieval, "get_embedding_provider", FakeEmbeddingProvider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Vocês entregam na Lua?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == ["human_offer_pending"]
    assert "quer que eu chame um atendente humano" in body["answer"].casefold()
    assert provider.prompts == []
    with database_engine.connect() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM ai_usage_records WHERE origin <> 'router'")
        ).scalar_one() == 0


def test_playground_answers_simple_greeting_without_calling_chat(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _base, agent = _base_agent(client, token)
    provider = FakeChatProvider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    _route(monkeypatch, {"route": "social", "social_kind": "greeting"})

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "iai tudo bem?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == []
    assert body["sources"] == []
    assert "como posso te ajudar" in body["answer"].casefold()
    assert provider.prompts == []
    with database_engine.connect() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM ai_usage_records WHERE origin <> 'router'")
        ).scalar_one() == 0


def test_playground_answers_agent_identity_without_calling_chat(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    _base, agent = _base_agent(client, token)
    provider = FakeChatProvider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    _route(monkeypatch, {"route": "social", "social_kind": "identity"})

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Você é uma agente virtual?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == []
    assert "sou um assistente virtual" in body["answer"].casefold()
    assert "não humano" in body["answer"].casefold()
    assert provider.prompts == []


def test_playground_rewrites_strong_faq_with_model(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "Existe estacionamento?",
            "answer": (
                "Temos duas vagas rotativas na frente da loja e convênio com "
                "estacionamento na Rua lateral, com desconto de 30% para clientes."
            ),
        },
        headers=_auth(token),
    )
    provider = FakeChatProvider(
        "Temos sim! São duas vagas rotativas na frente da loja e um convênio na rua lateral."
    )
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={
            "message": (
                "Vocês tem estacionamento? Eu vou de carro e queria deixar "
                "meu carro na sombra"
            )
        },
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == []
    assert body["sources"][0]["kind"] == "faq"
    assert body["answer"].startswith("Temos sim! São duas vagas rotativas")
    assert len(provider.calls) == 1
    assert "convênio com estacionamento" in provider.calls[0][-1].content
    with database_engine.connect() as connection:
        assert connection.execute(
            text(
                "SELECT count(*) FROM ai_usage_records "
                "WHERE status = 'succeeded' AND origin <> 'router'"
            )
        ).scalar_one() == 1


def test_provider_down_with_strong_faq_answers_faq_literally(client, monkeypatch) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "Existe estacionamento?",
            "answer": "Temos duas vagas rotativas na frente da loja.",
        },
        headers=_auth(token),
    )

    class BrokenProvider:
        def chat(self, messages, *, response_format=None):
            raise AIProviderError("fora do ar")

    monkeypatch.setattr(engine, "get_ai_provider", BrokenProvider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Existe estacionamento?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Temos duas vagas rotativas na frente da loja."
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == ["provider_unavailable", "faq_direct_fallback"]
    assert [source["kind"] for source in body["sources"]] == ["faq"]


def test_playground_answers_business_hours_faq_with_vcs_through_model(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={
            "question": "Qual é o horário de atendimento?",
            "answer": (
                "Atendemos de segunda a sexta das 08h às 19h e aos sábados "
                "das 08h às 14h. Não abrimos aos domingos."
            ),
        },
        headers=_auth(token),
    )
    provider = FakeChatProvider("Abrimos de segunda a sexta, das 08h às 19h, e sábado até 14h.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o horário de funcionamento de vcs?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == []
    assert body["sources"][0]["kind"] == "faq"
    assert "segunda a sexta" in body["answer"]
    assert len(provider.calls) == 1
    assert "Não abrimos aos domingos." in provider.calls[0][-1].content


def test_playground_offers_human_when_model_admits_missing_information(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/products",
        json={
            "name": "Produto VIP",
            "description": "Produto reservado para atendimento presencial.",
            "price_mode": "fixed",
            "price_amount": "99.90",
            "currency": "BRL",
            "availability": "available",
        },
        headers=_auth(token),
    )
    provider = FakeChatProvider(
        "Desculpe, mas não tenho informação suficiente sobre o local de atendimento."
    )
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Como funciona o Produto VIP?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["needs_human"] is False
    assert _own(body["warnings"]) == ["human_offer_pending"]
    assert "quer que eu chame um atendente humano" in body["answer"].casefold()
    assert len(provider.prompts) == 1


def test_playground_is_available_to_operator_and_is_tenant_isolated(
    client, monkeypatch
) -> None:
    signup = _signup(client)
    owner_token = signup["access_token"]
    base, agent = _base_agent(client, owner_token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Qual o horário?", "answer": "Das 8h às 18h."},
        headers=_auth(owner_token),
    )
    operator_token = _invite_operator(client, owner_token)
    provider = FakeChatProvider("Atendemos das 8h às 18h.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    allowed = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o horário?"},
        headers=_auth(operator_token),
    )
    assert allowed.status_code == 200

    other = _signup(client, "other@example.com", "Loja B")
    denied = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o horário?"},
        headers=_auth(other["access_token"]),
    )
    assert denied.status_code == 404


def test_provider_down_price_fallback_uses_lookup_items_ptbr(client, monkeypatch) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    for name, mode, amount, duration in (
        ("Corte clássico", "fixed", "45.00", 30),
        ("Coloração", "starting_at", "120.00", 60),
        ("Tratamento capilar", "on_request", None, None),
    ):
        assert client.post(
            f"/api/v1/knowledge/bases/{base['id']}/services",
            json={
                "name": name,
                "price_mode": mode,
                "price_amount": amount,
                "currency": "BRL",
                "availability": "available",
                "duration_minutes": duration,
            },
            headers=_auth(token),
        ).status_code == 201

    class BrokenProvider:
        def chat(self, messages, *, response_format=None):
            raise AIProviderError("segredo que não deve chegar à resposta")

    monkeypatch.setattr(engine, "get_ai_provider", BrokenProvider)
    import json as _json

    from app.agent_runtime import planner as planner_module

    class CatalogPlanner:
        def chat(self, messages, *, response_format=None, tools=None):
            text = {
                "Quanto custa o corte clássico?": "corte clássico",
                "Quanto custa a coloração?": "coloração",
                "Qual o valor do tratamento capilar?": "tratamento capilar",
            }[messages[-1].content]
            return AICompletion(
                content=_json.dumps({"route": "catalog", "confidence": 1.0,
                                     "catalog_query": {"text": text}}),
                provider="fake", model="planner", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: CatalogPlanner())

    def ask(message: str):
        response = client.post(
            f"/api/v1/ai/agents/{agent['id']}/playground",
            json={"message": message},
            headers=_auth(token),
        )
        assert response.status_code == 200
        assert "segredo" not in response.text
        return response.json()

    fixed = ask("Quanto custa o corte clássico?")
    assert fixed["answer"] == "Tenho sim. Corte clássico: R$ 45,00 · 30 min."
    assert fixed["needs_human"] is False
    assert _own(fixed["warnings"]) == ["provider_unavailable", "catalog_price_fallback"]
    assert [source["title"] for source in fixed["sources"]] == ["Corte clássico"]
    assert ask("Quanto custa a coloração?")["answer"] == (
        "Tenho sim. Coloração: a partir de R$ 120,00 · 60 min."
    )
    assert ask("Qual o valor do tratamento capilar?")["answer"] == (
        "Tenho sim. Tratamento capilar: sob consulta."
    )
    with database_engine.connect() as connection:
        usage = connection.execute(
            text(
                "SELECT status, failure_code, completed_at, provider_cost_amount "
                "FROM ai_usage_records WHERE origin <> 'router' ORDER BY started_at LIMIT 1"
            )
        ).mappings().one()
    assert usage["status"] == "failed"
    assert usage["failure_code"] == "provider_unavailable"
    assert usage["completed_at"] is not None
    assert usage["provider_cost_amount"] is None


def test_playground_always_merges_vector_documents(client, monkeypatch) -> None:
    signup = _signup(client)
    token = signup["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "A caneca vai na lava-louças?", "answer": "Sim."},
        headers=_auth(token),
    )
    provider = FakeChatProvider("A caneca é feita de cerâmica.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    monkeypatch.setattr(
        retrieval,
        "_search_document_chunks",
        lambda *args, **kwargs: [
            KnowledgeSearchResult(
                chunk_id="11111111-1111-1111-1111-111111111111",
                document_id="22222222-2222-2222-2222-222222222222",
                knowledge_base_id=base["id"],
                original_filename="catalogo.csv",
                sheet_name="catalogo",
                source_row_start=2,
                source_row_end=3,
                content="Caneca de cerâmica",
                score=0.91,
            )
        ],
    )

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "De que material é a caneca?"},
        headers=_auth(token),
    )
    assert response.status_code == 200
    sources = response.json()["sources"]
    # Antes da 0005 o documento só aparecia sem fonte estruturada.
    assert {source["kind"] for source in sources} == {"faq", "document"}
    document = next(source for source in sources if source["kind"] == "document")
    assert document["original_filename"] == "catalogo.csv"
    assert document["source_row_start"] == 2
    assert "Caneca de cerâmica" in provider.calls[0][-1].content


def test_prompt_contains_never_promise_line(client, monkeypatch) -> None:
    token = _signup(client)["access_token"]
    base, agent = _base_agent(client, token)
    assert client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={
            "emoji_usage": "none",
            "disclosure": "Sou a assistente virtual da Loja A.",
            "handoff_rules": ["cliente irritado", "pedido de reembolso"],
            "forbidden_topics": ["política"],
            "never_promise": ["resultado garantido"],
            "profile_extra_context": "Atendo somente a unidade Aldeota.",
        },
        headers=_auth(token),
    ).status_code == 200
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/products",
        json={
            "name": "Camiseta",
            "price_mode": "fixed",
            "price_amount": "49.90",
            "currency": "BRL",
            "availability": "available",
        },
        headers=_auth(token),
    )
    provider = FakeChatProvider()
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o preço da camiseta?"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    instructions = provider.calls[0][0].content
    assert provider.calls[0][0].role == "system"
    assert "Nunca prometa: resultado garantido" in instructions
    assert "Chame um atendente quando: cliente irritado; pedido de reembolso" in instructions
    assert "Não responda sobre: política" in instructions
    assert "Identificação: Sou a assistente virtual da Loja A." in instructions
    assert "Não use emojis." in instructions
    assert "[COMPLEMENTO DESTE FUNCIONÁRIO]\nAtendo somente a unidade Aldeota." in instructions
    assert "resultado garantido" not in provider.calls[0][-1].content


def test_context_builder_filters_excluded_profile_fields() -> None:
    import uuid

    from app.agents.models import Agent
    from app.ai.context_builder import ContextBudgets, build_agent_messages
    from app.ai.schemas import PlaygroundSource, PlaygroundSourceKind

    agent = Agent(
        name="Vendedor",
        objective="Atender.",
        personality="Prestativo.",
        communication_tone="Profissional",
        behavior_rules=[],
        emoji_usage="few",
        handoff_rules=[],
        forbidden_topics=[],
        never_promise=[],
        profile_excluded_fields=["address", "parking_or_access"],
    )
    location = PlaygroundSource(
        kind=PlaygroundSourceKind.COMPANY_PROFILE,
        source_id=uuid.uuid4(),
        knowledge_base_id=uuid.uuid4(),
        knowledge_base_name="Conhecimento principal",
        title="Perfil da empresa: localização",
        excerpt="Endereço: Rua A, 10\nPonto de referência: Praça\nEstacionamento ou acesso: Rua",
    )
    only_excluded = location.model_copy(
        update={"source_id": uuid.uuid4(), "excerpt": "Endereço: Rua B, 20"}
    )

    built = build_agent_messages(
        agent,
        None,
        "Onde fica?",
        [location, only_excluded],
        [],
        budgets=ContextBudgets.from_total(12_000),
    )
    prompt = "\n".join(message.content for message in built.messages)

    assert "Ponto de referência: Praça" in prompt
    assert "Rua A" not in prompt
    assert "Rua B" not in prompt
    assert "Estacionamento" not in prompt
    assert [source.excerpt for source in built.sources] == ["Ponto de referência: Praça"]


def test_model_answer_leaking_never_promise_offers_human(client, monkeypatch) -> None:
    token = _signup(client)["access_token"]
    base, agent = _base_agent(client, token)
    assert client.patch(
        f"/api/v1/agents/{agent['id']}",
        json={"never_promise": ["entrega no mesmo dia"]},
        headers=_auth(token),
    ).status_code == 200
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Qual o prazo de entrega?", "answer": "Até 5 dias úteis."},
        headers=_auth(token),
    )
    provider = FakeChatProvider("Fique tranquilo: garantimos entrega no mesmo dia!")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    response = client.post(
        f"/api/v1/ai/agents/{agent['id']}/playground",
        json={"message": "Qual o prazo de entrega?"},
        headers=_auth(token),
    )

    body = response.json()
    assert len(provider.calls) == 1
    assert _own(body["warnings"]) == ["instruction_leak"]
    assert "quer que eu chame um atendente humano" in body["answer"].casefold()
    assert "mesmo dia" not in body["answer"]


def test_catalog_lookup_endpoint_validates_and_isolates(client) -> None:
    token = _signup(client)["access_token"]
    base, agent = _base_agent(client, token)
    for name, category, amount in (
        ("Barba completa", "Barba", "35.00"),
        ("Corte clássico", "Corte", "45.00"),
    ):
        client.post(
            f"/api/v1/knowledge/bases/{base['id']}/services",
            json={"name": name, "category": category, "price_mode": "fixed",
                  "price_amount": amount, "currency": "BRL", "availability": "available",
                  "duration_minutes": 30},
            headers=_auth(token),
        )
    url = f"/api/v1/ai/agents/{agent['id']}/catalog-lookup"

    response = client.post(
        url, json={"text": "barba", "sort": "relevance", "limit": 5}, headers=_auth(token)
    )
    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body] == ["Barba completa"]
    assert body[0]["price_amount"] == "35.00"
    assert body[0]["duration_minutes"] == 30
    assert body[0]["kind"] == "service"
    assert "score" in body[0]

    by_price = client.post(
        url, json={"sort": "price_desc", "limit": 1}, headers=_auth(token)
    ).json()
    assert [item["name"] for item in by_price] == ["Corte clássico"]
    assert client.post(url, json={"text": "barba", "limit": 21}, headers=_auth(token)
                       ).status_code == 422
    assert client.post(url, json={"text": "barba"}, headers=_auth(token)).status_code == 422
    assert client.post(url, json={"limit": 0}, headers=_auth(token)).status_code == 422

    other = _signup(client, "other@example.com", "Loja B")
    assert client.post(
        url, json={"text": "barba", "limit": 5}, headers=_auth(other["access_token"])
    ).status_code == 404


def test_engine_uses_planner_queries_when_provided(client, db_session, monkeypatch) -> None:
    from app.agents.models import Agent
    from app.companies.models import Company
    from app.knowledge import catalog_lookup
    from app.knowledge.catalog_lookup import CatalogLookupQuery

    token = _signup(client)["access_token"]
    base, agent_data = _base_agent(client, token)
    for name, amount in (("Barba completa", "35.00"), ("Combo corte e barba", "70.00")):
        client.post(
            f"/api/v1/knowledge/bases/{base['id']}/services",
            json={"name": name, "price_mode": "fixed", "price_amount": amount,
                  "currency": "BRL", "availability": "available", "duration_minutes": 30},
            headers=_auth(token),
        )
    agent = db_session.get(Agent, agent_data["id"])
    company = db_session.get(Company, agent.company_id)
    provider = FakeChatProvider("A barba completa é a mais em conta.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)
    searched: list[str] = []
    original_search = retrieval.search_knowledge
    monkeypatch.setattr(
        retrieval,
        "search_knowledge",
        lambda db, company, agent, query, *, limit: searched.append(query)
        or original_search(db, company, agent, query, limit=limit),
    )
    monkeypatch.setattr(
        catalog_lookup,
        "query_from_message",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("não deve interpretar")),
    )

    result = engine.run_for_agent(
        db_session,
        company,
        agent,
        "oi, e o mais barato?",
        history=[],
        retrieval_query="qual o serviço de barba mais barato",
        catalog_query=CatalogLookupQuery(text="barba", sort="price_asc"),
    )

    assert searched == ["qual o serviço de barba mais barato"]
    assert len(provider.calls) == 1
    catalog_part = provider.calls[0][-1].content.split("CATÁLOGO CONSULTADO")[1]
    assert catalog_part.index("Barba completa") < catalog_part.index("Combo corte e barba")
    assert provider.calls[0][-1].content.endswith("MENSAGEM DO CLIENTE:\noi, e o mais barato?")
    assert result.answer == "A barba completa é a mais em conta."


def test_playground_routes_through_planner_in_llm_mode(client, monkeypatch) -> None:
    import json as _json

    from app.agent_runtime import planner as planner_module
    from app.core.config import get_settings

    token = _signup(client)["access_token"]
    base, agent = _base_agent(client, token)
    client.post(
        f"/api/v1/knowledge/bases/{base['id']}/faqs",
        json={"question": "Qual o horário?", "answer": "Das 8h às 18h."},
        headers=_auth(token),
    )
    decisions = {
        "fala aí": {"route": "social", "confidence": 0.9, "social_kind": "greeting"},
        "e que horas vocês abrem?": {"route": "answer", "confidence": 0.9,
                                     "retrieval_query": "qual o horário"},
        "bora marcar pra amanhã": {"route": "scheduling", "confidence": 0.9,
                                   "scheduling_signal": {"operation": "create"}},
    }

    class Router:
        def chat(self, messages, *, response_format=None):
            return AICompletion(
                content=_json.dumps(decisions.get(messages[-1].content)),
                provider="fake", model="router", usage=AICompletionUsage(),
            )

    monkeypatch.setattr(get_settings(), "agent_router", "llm")
    monkeypatch.setattr(planner_module, "build_router_provider", lambda _s: Router())
    provider = FakeChatProvider("Abrimos às 8h.")
    monkeypatch.setattr(engine, "get_ai_provider", lambda: provider)

    def ask(message: str) -> dict:
        response = client.post(
            f"/api/v1/ai/agents/{agent['id']}/playground",
            json={"message": message},
            headers=_auth(token),
        )
        assert response.status_code == 200
        return response.json()

    social = ask("fala aí")
    answer = ask("e que horas vocês abrem?")
    scheduling = ask("bora marcar pra amanhã")
    fallback = ask("mensagem que o planner não sabe")
    human = ask("quero falar com atendente")

    assert social["answer"].startswith("Olá! Tudo bem? Eu sou Vendedor.")
    assert social["warnings"] == ["router:social", "router_source:llm"]
    assert answer["answer"] == "Abrimos às 8h."
    assert answer["warnings"] == ["router:answer", "router_source:llm"]
    assert "Das 8h às 18h." in provider.calls[0][-1].content
    assert scheduling["needs_human"] is True
    assert scheduling["warnings"][0] == "appointment_disabled"
    assert "router_fallback:schema_violation" in fallback["warnings"]
    assert human["needs_human"] is True and human["warnings"] == ["human_requested"]
    # Só a rota answer chega ao modelo; o fallback sem evidência oferece humano.
    assert len(provider.calls) == 1
