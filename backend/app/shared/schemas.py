"""Schemas Pydantic compartilhados entre módulos.

Ex.: envelope de paginação. Schemas específicos de cada domínio vivem no
próprio módulo (agents/schemas.py, companies/schemas.py, etc.).
"""

from pydantic import BaseModel


class Page[T](BaseModel):
    """Resposta paginada padrão."""

    items: list[T]
    total: int
    page: int
    size: int
