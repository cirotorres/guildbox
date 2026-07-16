"""Fronteira única com os provedores de modelos de IA.

Regra crítica (doc 02 e doc 03): NENHUM outro módulo fala com OpenAI ou
qualquer provedor. Toda chamada passa por aqui. Isso permite trocar de
modelo/provedor sem impacto no restante do sistema (BR-038/039).
"""

from typing import Protocol


class AIProvider(Protocol):
    """Contrato mínimo de um provedor de IA."""

    def complete(self, context: str) -> str:
        """Recebe o contexto já construído e retorna a resposta do modelo."""
        ...


# A implementação concreta (ex.: OpenAIProvider) e a seleção via Settings
# serão adicionadas na Fase 1. O cliente nunca escolhe o modelo.
