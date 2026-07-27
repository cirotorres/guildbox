"""Roteador agregado da API.

Cada módulo de negócio expõe seu próprio `router`. Aqui apenas os reunimos
sob /api/v1. Adicionar um módulo novo = uma linha de include.
"""

from fastapi import APIRouter

from app.agents.router import router as agents_router
from app.ai.router import router as ai_router
from app.auth.router import router as auth_router
from app.channels.router import router as channels_router
from app.channels.webhook_router import router as channel_webhooks_router
from app.companies.router import router as companies_router
from app.conversations.router import router as conversations_router
from app.documents.router import router as documents_router
from app.knowledge.router import router as knowledge_router
from app.scheduling.router import router as scheduling_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(companies_router, prefix="/companies", tags=["companies"])
api_router.include_router(channels_router, prefix="/channels", tags=["channels"])
api_router.include_router(channel_webhooks_router, prefix="/webhooks", tags=["webhooks"])
api_router.include_router(agents_router, prefix="/agents", tags=["agents"])
api_router.include_router(knowledge_router, prefix="/knowledge", tags=["knowledge"])
api_router.include_router(documents_router, prefix="/knowledge", tags=["documents"])
api_router.include_router(ai_router, prefix="/ai", tags=["ai"])
api_router.include_router(conversations_router, prefix="/conversations", tags=["conversations"])
api_router.include_router(scheduling_router, prefix="/scheduling", tags=["scheduling"])
