"""Configuração da conexão com o PostgreSQL (SQLAlchemy 2.0).

Expõe o engine, a factory de sessões e a dependência `get_db` usada pelos
routers. Nenhuma regra de negócio vive aqui — apenas infraestrutura.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Generator[Session, None, None]:
    """Dependência FastAPI: fornece uma sessão e garante o fechamento."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
