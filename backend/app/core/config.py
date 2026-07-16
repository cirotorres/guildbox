"""Configuração central da aplicação.

Todas as variáveis de ambiente são lidas em um único lugar, via
pydantic-settings. Nenhum outro módulo deve ler os.environ diretamente —
isso mantém a configuração centralizada e testável.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Aplicação
    app_env: str = "development"
    app_debug: bool = True

    # Banco de dados
    database_url: str

    # Redis (cache e filas)
    redis_url: str

    # Autenticação
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    # IA — uso interno, nunca exposto ao cliente (BR-038)
    ai_provider: str = "openai"
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"

    # Armazenamento de objetos (S3-compatível)
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "guildbox-documents"

    # E-mail (Resend). Sem chave, o sistema usa um remetente de console (dev):
    # o fluxo funciona ponta a ponta e o link do convite vai para o log.
    resend_api_key: str = ""
    email_from: str = "GuildBox <no-reply@guildbox.local>"

    # Frontend — base para montar links enviados por e-mail (ex.: convites).
    frontend_url: str = "http://localhost:5173"

    # Convites de Operator (BR-003): validade do link.
    invitation_expire_hours: int = 168  # 7 dias


@lru_cache
def get_settings() -> Settings:
    """Retorna as Settings em cache (lidas uma única vez por processo)."""
    return Settings()
