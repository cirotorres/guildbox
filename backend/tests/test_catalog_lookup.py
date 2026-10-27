"""Consulta estruturada do catálogo (spec 0006)."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.agents.models import Agent
from app.companies.models import Company
from app.core.database import engine as database_engine
from app.knowledge.catalog_lookup import CatalogLookupQuery, lookup, query_from_message
from app.knowledge.pricing import format_price


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client, email: str, company: str) -> str:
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


def _base(client, token: str, name: str = "Barbearia") -> dict:
    return client.post(
        "/api/v1/knowledge/bases", json={"name": name}, headers=_auth(token)
    ).json()


def _agent(client, token: str, base_ids: list[str]) -> dict:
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
    assert client.put(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        json={"knowledge_base_ids": base_ids},
        headers=_auth(token),
    ).status_code == 200
    return agent


SERVICES = (
    ("Corte clássico", "Corte", "fixed", "45.00", 30, "Corte masculino tradicional."),
    ("Corte degradê", "Corte", "starting_at", "55.00", 45, "Degradê na máquina."),
    ("Barba completa", "Barba", "fixed", "35.00", 30, "Toalha quente e navalha."),
    ("Combo corte e barba", "Corte", "fixed", "70.00", 60, "Corte com barba completa."),
)
PRODUCTS = (
    ("Pomada modeladora", "Produtos", "fixed", "39.90", "Efeito matte."),
    ("Shampoo especial", "Produtos", "on_request", None, "Linha profissional."),
)


def _create_catalog(client, token: str, base_id: str) -> dict[str, str]:
    ids: dict[str, str] = {}
    for name, category, mode, amount, duration, description in SERVICES:
        response = client.post(
            f"/api/v1/knowledge/bases/{base_id}/services",
            json={
                "name": name,
                "category": category,
                "description": description,
                "price_mode": mode,
                "price_amount": amount,
                "currency": "BRL",
                "availability": "available",
                "duration_minutes": duration,
                "requires_scheduling": True,
            },
            headers=_auth(token),
        )
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    for name, category, mode, amount, description in PRODUCTS:
        response = client.post(
            f"/api/v1/knowledge/bases/{base_id}/products",
            json={
                "name": name,
                "category": category,
                "description": description,
                "price_mode": mode,
                "price_amount": amount,
                "currency": "BRL",
                "availability": "available",
                "sku": f"SKU-{len(ids)}",
                "unit": "un",
            },
            headers=_auth(token),
        )
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    return ids


@pytest.fixture
def barbershop(client, db_session):
    token = _signup(client, "owner@example.com", "Barbearia A")
    base = _base(client, token)
    ids = _create_catalog(client, token, base["id"])
    agent_data = _agent(client, token, [base["id"]])
    agent = db_session.get(Agent, uuid.UUID(agent_data["id"]))
    company = db_session.get(Company, agent.company_id)
    return {"token": token, "base": base, "ids": ids, "agent": agent, "company": company}


def _names(items) -> list[str]:
    return [item.name for item in items]


def test_lookup_matches_by_name_and_typo_and_cuts_unrelated(barbershop, db_session) -> None:
    agent, company = barbershop["agent"], barbershop["company"]

    exact = lookup(db_session, company, agent, CatalogLookupQuery(text="barba"))
    typo = lookup(db_session, company, agent, CatalogLookupQuery(text="brba"))

    assert _names(exact)[:2] == ["Barba completa", "Combo corte e barba"]
    assert exact[0].score > exact[1].score
    assert "Pomada modeladora" not in _names(exact)
    assert "Corte clássico" not in _names(exact)
    assert "Barba completa" in _names(typo)
    assert "Pomada modeladora" not in _names(typo)
    assert "Shampoo especial" not in _names(typo)
    first = exact[0]
    assert first.kind == "service"
    assert first.category == "Barba"
    assert first.price_amount == Decimal("35.00")
    assert first.duration_minutes == 30
    assert first.requires_scheduling is True
    assert first.sku is None


def test_lookup_sort_price_asc_excludes_on_request(barbershop, db_session) -> None:
    agent, company = barbershop["agent"], barbershop["company"]

    items = lookup(
        db_session, company, agent, CatalogLookupQuery(text=None, sort="price_asc", limit=None)
    )

    assert _names(items) == [
        "Barba completa",
        "Pomada modeladora",
        "Corte clássico",
        "Corte degradê",
        "Combo corte e barba",
    ]
    descending = lookup(
        db_session, company, agent, CatalogLookupQuery(text=None, sort="price_desc", limit=2)
    )
    assert _names(descending) == ["Combo corte e barba", "Corte degradê"]


def test_lookup_filters_kind_category_and_price_range(barbershop, db_session) -> None:
    agent, company = barbershop["agent"], barbershop["company"]

    cheap = lookup(
        db_session, company, agent,
        CatalogLookupQuery(text=None, max_price=Decimal("50"), limit=None),
    )
    products = lookup(
        db_session, company, agent, CatalogLookupQuery(text=None, kind="product", limit=None)
    )
    beard = lookup(
        db_session, company, agent, CatalogLookupQuery(text=None, category="Barba", limit=None)
    )
    ranged = lookup(
        db_session, company, agent,
        CatalogLookupQuery(
            text=None, min_price=Decimal("40"), max_price=Decimal("60"), sort="price_asc"
        ),
    )

    assert set(_names(cheap)) == {
        "Corte clássico", "Barba completa", "Pomada modeladora", "Shampoo especial"
    }
    # Sob consulta entra ao final quando a ordenação é por relevância.
    assert _names(cheap)[-1] == "Shampoo especial"
    assert _names(products) == ["Pomada modeladora", "Shampoo especial"]
    assert products[0].sku and products[0].unit == "un" and products[0].duration_minutes is None
    assert _names(beard) == ["Barba completa"]
    assert _names(ranged) == ["Corte clássico", "Corte degradê"]


def test_lookup_limit_none_returns_all(barbershop, db_session) -> None:
    agent, company = barbershop["agent"], barbershop["company"]

    everything = lookup(db_session, company, agent, CatalogLookupQuery(text=None, limit=None))
    default = lookup(db_session, company, agent, CatalogLookupQuery(text=None))

    assert len(everything) == 6
    assert _names(everything) == sorted(_names(everything), key=str.casefold)
    assert len(default) == 5


def test_lookup_only_available(barbershop, client, db_session) -> None:
    agent, company = barbershop["agent"], barbershop["company"]
    assert client.patch(
        f"/api/v1/knowledge/services/{barbershop['ids']['Corte degradê']}",
        json={"availability": "unavailable"},
        headers=_auth(barbershop["token"]),
    ).status_code == 200

    available = lookup(
        db_session, company, agent,
        CatalogLookupQuery(text=None, kind="service", only_available=True, limit=None),
    )

    assert "Corte degradê" not in _names(available)
    assert len(available) == 3


def test_lookup_is_isolated_by_agent_base_status_and_tenant(
    barbershop, client, db_session
) -> None:
    token = barbershop["token"]
    agent, company = barbershop["agent"], barbershop["company"]
    unlinked = _base(client, token, "Não associada")
    client.post(
        f"/api/v1/knowledge/bases/{unlinked['id']}/services",
        json={"name": "Barba de base solta", "price_mode": "fixed", "price_amount": "1.00",
              "currency": "BRL", "availability": "available"},
        headers=_auth(token),
    )
    archived = _base(client, token, "Arquivada")
    client.post(
        f"/api/v1/knowledge/bases/{archived['id']}/services",
        json={"name": "Barba arquivada na base", "price_mode": "fixed", "price_amount": "1.00",
              "currency": "BRL", "availability": "available"},
        headers=_auth(token),
    )
    client.put(
        f"/api/v1/agents/{agent.id}/knowledge-bases",
        json={"knowledge_base_ids": [barbershop["base"]["id"], archived["id"]]},
        headers=_auth(token),
    )
    # A API não arquiva Base associada; o filtro do lookup é defesa extra.
    with database_engine.begin() as connection:
        connection.execute(
            text("UPDATE knowledge_bases SET status = 'archived' WHERE id = :id"),
            {"id": archived["id"]},
        )
    assert client.patch(
        f"/api/v1/knowledge/services/{barbershop['ids']['Combo corte e barba']}",
        json={"status": "archived"},
        headers=_auth(token),
    ).status_code == 200
    other_token = _signup(client, "other@example.com", "Barbearia B")
    other_base = _base(client, other_token)
    client.post(
        f"/api/v1/knowledge/bases/{other_base['id']}/services",
        json={"name": "Barba da concorrência", "price_mode": "fixed", "price_amount": "1.00",
              "currency": "BRL", "availability": "available"},
        headers=_auth(other_token),
    )
    db_session.expire_all()

    items = lookup(db_session, company, agent, CatalogLookupQuery(text="barba", limit=None))

    assert _names(items) == ["Barba completa"]
    other_agent = db_session.scalar(
        select(Agent).where(Agent.company_id != company.id)
    )
    assert other_agent is None or lookup(
        db_session, company, other_agent, CatalogLookupQuery(text="barba")
    ) == []


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("mode", "amount", "currency", "expected"),
    [
        ("fixed", Decimal("45"), "BRL", "R$ 45,00"),
        ("starting_at", Decimal("1234.5"), "BRL", "a partir de R$ 1.234,50"),
        ("on_request", None, "BRL", "sob consulta"),
        ("fixed", None, "BRL", "sob consulta"),
        ("fixed", Decimal("9.9"), "USD", "USD 9,90"),
    ],
)
def test_format_price_ptbr(mode, amount, currency, expected) -> None:
    assert format_price(mode, amount, currency) == expected



@pytest.mark.no_db
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("qual o mais barato de barba?", {"sort": "price_asc", "text": "barba"}),
        ("tem algo até 50 reais?", {"max_price": Decimal("50"), "text": None}),
        ("qual o endereço?", None),
        ("qual o horário de vocês?", None),
        ("obrigado!", None),
        ("quanto custa o corte?", {"sort": "relevance", "text": "corte"}),
        ("quais produtos vocês vendem?", {"kind": "product", "text": None}),
        ("qual o serviço mais caro?", {"kind": "service", "sort": "price_desc", "text": None}),
        ("tem pomada no máximo 40?", {"max_price": Decimal("40"), "text": "pomada"}),
        ("até R$ 59,90 tem corte?", {"max_price": Decimal("59.90"), "text": "corte"}),
        ("qual o mais econômico?", {"sort": "price_asc", "text": None}),
        ("vocês fazem luzes?", {"text": "luzes"}),
    ],
)
def test_query_from_message_cases(message, expected) -> None:
    query = query_from_message(message)

    if expected is None:
        assert query is None
        return
    assert query is not None
    for field, value in expected.items():
        assert getattr(query, field) == value, field


@pytest.mark.no_db
def test_query_from_message_uses_catalog_terms_as_signal() -> None:
    assert query_from_message("e barba?") is None
    query = query_from_message("e barba?", catalog_terms=["Barba completa", "Barba"])
    assert query is not None and query.text == "barba"


@pytest.mark.no_db
def test_query_from_message_keeps_accents_in_text() -> None:
    query = query_from_message("Quanto custa o corte clássico?")
    assert query is not None and query.text == "corte clássico"
