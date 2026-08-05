"""Fixtures de teste.

Os testes de integração usam o mesmo Postgres de desenvolvimento. Antes de
cada teste as tabelas são limpas (TRUNCATE ... CASCADE), garantindo
isolamento sem recriar o schema a cada vez. O database é obrigatoriamente
separado do desenvolvimento para que a suíte nunca apague dados do piloto.

Pré-requisito: `alembic upgrade head` já aplicado no banco de dev.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
development_database_url = os.environ.get("DATABASE_URL", "").strip()
test_database_url = os.environ.get("DATABASE_URL_TEST", "").strip()
if not test_database_url:
    raise RuntimeError("DATABASE_URL_TEST é obrigatório para executar a suíte.")
if test_database_url == development_database_url:
    raise RuntimeError("DATABASE_URL_TEST deve ser diferente de DATABASE_URL.")
os.environ["DATABASE_URL"] = test_database_url
os.environ["APP_ENV"] = "test"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database(request) -> None:
    """Zera as tabelas de domínio antes de cada teste."""
    if request.node.get_closest_marker("no_db"):
        return
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE companies CASCADE"))


@pytest.fixture
def client():
    """Fecha o portal/thread do TestClient antes da limpeza do próximo teste."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
