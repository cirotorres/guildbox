"""Customer, Conversation e Message — histórico de atendimento (BR-034..037).

Registra clientes (que NÃO são usuários do GuildBox), conversas e mensagens.
Histórico mantido por até 6 meses com exportação antes da remoção (BR-035/036).

Endpoints ainda não implementados; router registrado para fixar o contrato.
"""

from fastapi import APIRouter

router = APIRouter()
