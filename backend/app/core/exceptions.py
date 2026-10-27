"""Exceções de domínio e seus handlers HTTP.

As regras de negócio lançam exceções semânticas (ex.: NotFoundError) sem
conhecer detalhes de HTTP. O mapeamento para status code acontece aqui,
mantendo os serviços desacoplados da camada web.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base para erros de negócio. status_code padrão = 400."""

    status_code = 400

    def __init__(self, message: str, *, detail: dict | None = None):
        self.message = message
        # `detail` estruturado quando o cliente precisa de mais que a mensagem
        # (ex.: o id do rascunho existente num 409).
        self.detail = detail
        super().__init__(message)


class NotFoundError(DomainError):
    status_code = 404


class PermissionDeniedError(DomainError):
    status_code = 403


class PlanLimitError(DomainError):
    """Limite do plano atingido (BR-013..015)."""

    status_code = 409


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
        detail = exc.detail if exc.detail is not None else exc.message
        return JSONResponse(status_code=exc.status_code, content={"detail": detail})
