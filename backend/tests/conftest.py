"""Fixtures de teste.

Os testes de integração usam o mesmo Postgres de desenvolvimento. Antes de
cada teste as tabelas são limpas (TRUNCATE ... CASCADE), garantindo
isolamento sem recriar o schema a cada vez.

Pré-requisito: `alembic upgrade head` já aplicado no banco de dev.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import SessionLocal, engine
from app.main import app


@pytest.fixture(autouse=True)
def clean_database() -> None:
    """Zera as tabelas de domínio antes de cada teste."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE companies CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
