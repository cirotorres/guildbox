"""Ponto de entrada da API FastAPI do GuildBox.

Responsabilidade única: criar a aplicação, registrar middlewares, handlers
de exceção e o roteador agregado. Nenhuma regra de negócio vive aqui.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers

settings = get_settings()

app = FastAPI(
    title="GuildBox API",
    version="0.1.0",
    debug=settings.app_debug,
)

if settings.cors_allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

register_exception_handlers(app)
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["infra"])
def health() -> dict[str, str]:
    """Verificação simples de disponibilidade para orquestradores/Docker."""
    return {"status": "ok"}
