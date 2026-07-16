"""Agent — o Funcionário Virtual (BR-016..024).

Dono da persona, regras de comportamento e configurações do agente. Um
Channel pode ter vários agentes, mas só um ativo no MVP (BR-019).

O usuário nunca edita prompts (BR-022); as configurações são traduzidas em
contexto pelo módulo ai. Endpoints ainda não implementados.
"""

from fastapi import APIRouter

router = APIRouter()
