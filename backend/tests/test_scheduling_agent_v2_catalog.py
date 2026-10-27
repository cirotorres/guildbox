"""Agenda V2 lê o catálogo pela consulta estruturada (spec 0006 §5, CA-8)."""

from types import SimpleNamespace

from app.agent_runtime import scheduling as runtime_scheduling


def test_available_services_reads_catalog_via_lookup_without_truncating(
    client, db_session, monkeypatch
) -> None:
    """Spec 0006 §5 (CA-8): mesmo conjunto agendável de antes, via `lookup`."""
    from app.agents.models import Agent
    from app.companies.models import Company
    from app.knowledge import catalog_lookup

    token = client.post(
        "/api/v1/auth/signup",
        json={"company_name": "Barbearia", "owner_name": "Dono",
              "email": "owner@example.com", "password": "supersecret"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    base = client.post("/api/v1/knowledge/bases", json={"name": "Agenda"}, headers=headers).json()

    def service(name: str, **overrides) -> str:
        payload = {"name": name, "price_mode": "fixed", "price_amount": "45.00",
                   "currency": "BRL", "availability": "available", "duration_minutes": 30,
                   "requires_scheduling": True}
        payload.update(overrides)
        response = client.post(
            f"/api/v1/knowledge/bases/{base['id']}/services", json=payload, headers=headers
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    for index in range(25):
        service(f"Serviço {index:02d}", price_amount=f"{40 + index}.00")
    service("Sob consulta", price_mode="on_request", price_amount=None,
            availability="on_request")
    service("Sem agenda", requires_scheduling=False)
    service("Indisponível", availability="unavailable")
    service("Sem duração", duration_minutes=None)
    archived = service("Arquivado")
    client.patch(f"/api/v1/knowledge/services/{archived}", json={"status": "archived"},
                 headers=headers)
    channel = client.post("/api/v1/channels", json={"type": "instagram", "name": "IG"},
                          headers=headers).json()
    agent_data = client.post(
        "/api/v1/agents",
        json={"channel_id": channel["id"], "name": "Bia", "objective": "Atender.",
              "personality": "Prestativa.", "communication_tone": "Leve"},
        headers=headers,
    ).json()
    client.put(f"/api/v1/agents/{agent_data['id']}/knowledge-bases",
               json={"knowledge_base_ids": [base["id"]]}, headers=headers)
    agent = db_session.get(Agent, agent_data["id"])
    company = db_session.get(Company, agent.company_id)
    context = SimpleNamespace(db=db_session, company=company, agent=agent)
    # Mesmo conjunto da consulta antiga da V2 (removida com a V1 na 0009):
    # agendável, com duração e não indisponível, em ordem de nome.
    before = sorted([f"Serviço {index:02d}" for index in range(25)] + ["Sob consulta"])
    calls = []
    original_lookup = catalog_lookup.lookup
    monkeypatch.setattr(
        runtime_scheduling.catalog_lookup,
        "lookup",
        lambda *args: calls.append(args[-1]) or original_lookup(*args),
    )

    services = runtime_scheduling._available_services(context)

    assert len(calls) == 1 and calls[0].kind == "service" and calls[0].limit is None
    assert [item["name"] for item in services] == before
    assert len(services) == 26
    assert set(services[0]) == {
        "id", "name", "description", "price_mode", "price_amount", "currency",
        "duration_minutes",
    }
    first = next(item for item in services if item["name"] == "Serviço 00")
    assert first["price_amount"] == "40.00" and first["duration_minutes"] == 30
    on_request = next(item for item in services if item["name"] == "Sob consulta")
    from app.knowledge.pricing import format_price

    assert format_price(
        on_request["price_mode"], on_request["price_amount"], on_request["currency"]
    ) == "sob consulta"
    assert not hasattr(runtime_scheduling, "_format_service_price")
