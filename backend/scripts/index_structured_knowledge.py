"""Indexa semanticamente políticas, FAQ, produtos, serviços e o Perfil (Base principal).

Uso no container:
    python /app/scripts/index_structured_knowledge.py --email ciro@ciro.com
    python /app/scripts/index_structured_knowledge.py --email ciro@ciro.com --base Geral
"""

import argparse

from sqlalchemy import func, select

from app.companies.models import User
from app.core.database import SessionLocal
from app.knowledge.models import KnowledgeBase, KnowledgeBaseStatus
from app.knowledge.structured_indexing import index_structured_knowledge_base


def run(email: str, base_name: str | None) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            raise RuntimeError(f"Usuário {email!r} não encontrado.")

        stmt = select(KnowledgeBase).where(
            KnowledgeBase.company_id == user.company_id,
            KnowledgeBase.status == KnowledgeBaseStatus.ACTIVE,
        )
        if base_name:
            stmt = stmt.where(func.lower(KnowledgeBase.name) == base_name.lower())
        # Sem nome, a Base principal vem primeiro: é nela que o Perfil é indexado.
        base = db.scalar(
            stmt.order_by(KnowledgeBase.is_primary.desc(), KnowledgeBase.created_at.desc())
        )
        if base is None:
            suffix = f" chamada {base_name!r}" if base_name else ""
            raise RuntimeError(f"Nenhuma Base de Conhecimento ativa{suffix}.")

        result = index_structured_knowledge_base(db, user.company, base.id)
        print(f"Company: {user.company_id}")
        print(f"Base: {base.name} ({base.id})")
        print(f"Indexados: {result.indexed}")
        print(f"Embeddings antigos removidos: {result.deleted}")
        print(f"Ignorados: {result.skipped}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="ciro@ciro.com")
    parser.add_argument("--base")
    args = parser.parse_args()
    run(args.email, args.base)


if __name__ == "__main__":
    main()
