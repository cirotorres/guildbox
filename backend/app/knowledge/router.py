"""Knowledge — fontes de conhecimento da empresa (BR-025..029).

Grupos: Documentos, FAQ, Produtos/Serviços, Regras da Empresa. Cada grupo tem
estratégia própria de processamento (ex.: produtos como dados estruturados;
regras aplicadas como instruções, não busca vetorial).

Pertence à Company (não ao Agent), pois o mesmo conhecimento serve vários
agentes. Endpoints ainda não implementados.
"""

from fastapi import APIRouter

router = APIRouter()
