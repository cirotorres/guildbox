"""Configuração da conexão com o PostgreSQL (SQLAlchemy 2.0).

Expõe o engine, a factory de sessões e a dependência `get_db` usada pelos
routers. Nenhuma regra de negócio vive aqui — apenas infraestrutura.
"""

from collections.abc import Generator, Iterator
from contextlib import contextmanager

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


ATOMIC_INFO_KEY = "atomic_depth"


def commit_or_flush(db: Session) -> None:
    """Comita, ou só envia ao banco quando há uma fronteira `atomic` aberta."""
    if db.info.get(ATOMIC_INFO_KEY):
        db.flush()
    else:
        db.commit()


@contextmanager
def atomic(db: Session) -> Iterator[None]:
    """Uma única transação: os serviços chamados dentro dela não comitam.

    Locks (`FOR UPDATE`) adquiridos dentro valem até o commit final; qualquer
    exceção desfaz tudo. Fronteiras aninhadas se juntam à externa.
    """
    depth = db.info.get(ATOMIC_INFO_KEY, 0)
    db.info[ATOMIC_INFO_KEY] = depth + 1
    try:
        yield
    except Exception:
        if depth == 0:
            db.info.pop(ATOMIC_INFO_KEY, None)
            db.rollback()
        raise
    finally:
        if db.info.get(ATOMIC_INFO_KEY):
            db.info[ATOMIC_INFO_KEY] = depth
    if depth == 0:
        db.info.pop(ATOMIC_INFO_KEY, None)
        db.commit()
