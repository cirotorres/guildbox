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
    """Dependência FastAPI: fornece uma sessão e garante o fechamento.

    Reindexações pedidas durante a requisição são enviadas ao worker uma única
    vez, no fim, e só se a requisição terminou sem exceção (spec 0007 §2).
    """
    from app.knowledge.structured_indexing import REINDEX_INFO_KEY, enqueue_pending_reindex

    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.info.pop(REINDEX_INFO_KEY, None)
        raise
    else:
        enqueue_pending_reindex(db)
    finally:
        db.close()
