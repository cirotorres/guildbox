"""Configuração central da aplicação.

Todas as variáveis de ambiente são lidas em um único lugar, via
pydantic-settings. Nenhum outro módulo deve ler os.environ diretamente —
isso mantém a configuração centralizada e testável.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from app.core.network_policy import canonical_endpoint, is_loopback_host, offline_violations_for_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Aplicação
    app_env: str = "development"
    app_debug: bool = True
    cors_allowed_origins: list[str] = ["http://localhost:5173"]
    plan_limits_enabled: bool = False
    # Perfil de rede (spec 0010). `offline` recusa na carga qualquer destino
    # externo: IA, banco, Redis, storage, canais e e-mail precisam ser locais.
    network_profile: Literal["default", "offline"] = "default"

    # Banco de dados
    database_url: str

    # Redis (cache e filas)
    redis_url: str
    upstash_redis_url: str = ""

    # Autenticação
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    password_reset_expire_minutes: int = 30

    # IA — uso interno, nunca exposto ao cliente (BR-038)
    ai_provider: str = "openai"
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"

    # Ollama possui credencial própria para evitar enviar acidentalmente a
    # chave de outro provedor ao Ollama Cloud.
    ollama_api_key: str = ""
    ollama_base_url: str = "https://ollama.com"
    ollama_chat_model: str = ""
    ollama_embedding_base_url: str = "http://localhost:11434"
    ollama_embedding_api_key: str = ""
    ollama_embedding_model: str = "embeddinggemma"
    ollama_timeout_seconds: float = 30.0
    # Provedor de embeddings independente do chat (spec 0010). `ollama` usa
    # OLLAMA_EMBEDDING_*; nunca herda a chave do chat de outro endpoint.
    embedding_provider: str = "ollama"
    # Operator-defined model revision/digest: change when weights behind a tag change.
    embedding_space_revision: str = ""
    # Explicit compatibility opt-in ONLY after verifying the historical Ollama space.
    embedding_legacy_space: bool = False

    # Provedor OpenAI-compatible (spec 0010, P1). Selecionável por função via
    # AI_PROVIDER, AGENT_ROUTER_PROVIDER, SCHEDULING_AGENT_V2_PROVIDER e
    # EMBEDDING_PROVIDER = `openai_compatible`. A base inclui o prefixo da API
    # (ex.: https://host/v1). Embeddings com URL vazia herdam URL e chave daqui.
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""
    openai_compatible_chat_model: str = ""
    openai_compatible_embedding_base_url: str = ""
    openai_compatible_embedding_api_key: str = ""
    openai_compatible_embedding_model: str = ""
    openai_compatible_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    # Capacidades declaradas pelo operador: nem todo servidor compatível suporta tudo.
    openai_compatible_supports_tools: bool = True
    openai_compatible_structured_output: Literal["json_schema", "json_object"] = "json_schema"

    scheduling_agent_v2_provider: str = "ollama"
    scheduling_agent_v2_model: str = "qwen3.5:4b"
    scheduling_agent_v2_base_url: str = ""
    scheduling_agent_v2_api_key: str = ""
    scheduling_agent_v2_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    scheduling_agent_v2_max_turns: int = Field(default=12, ge=1, le=50)
    scheduling_agent_v2_session_ttl_minutes: int = Field(default=30, ge=5, le=1_440)

    # Roteador por inferência. `llm` (padrão desde a 0009) usa o planner;
    # `tools` deixa o modelo principal planejar com ferramentas, caindo no
    # `llm` quando o modelo não as suporta.
    agent_router: Literal["llm", "tools"] = "llm"
    agent_router_provider: str = "ollama"
    agent_router_model: str = "qwen3.5:4b"
    agent_router_base_url: str = ""
    agent_router_api_key: str = ""
    agent_router_timeout_seconds: float = Field(default=4.0, ge=0.5, le=30.0)
    agent_router_min_confidence: float = Field(default=0.55, ge=0.0, le=1.0)
    agent_router_history_messages: int = Field(default=6, ge=0, le=20)
    # `think` do Ollama para o planner; vazio não envia (ex.: "low" no gpt-oss).
    agent_router_think: str = ""
    # Modo `tools` (spec 0009): rodadas de ferramentas antes da resposta final.
    agent_router_max_tool_rounds: int = Field(default=2, ge=1, le=5)

    # Armazenamento de objetos (S3-compatível)
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "guildbox-documents"

    # Documentos do MVP. O backend local é substituível por S3/MinIO sem
    # alterar o contrato HTTP nem os metadados persistidos.
    document_storage_backend: str = "local"
    document_local_storage_path: str = str(
        Path(__file__).resolve().parents[3] / "local-documents" / "storage"
    )
    document_max_file_size_mb: int = Field(default=10, ge=1, le=100)
    document_max_rows: int = Field(default=50_000, ge=1, le=1_000_000)
    document_max_xlsx_sheets: int = Field(default=20, ge=1, le=100)
    document_xlsx_max_uncompressed_mb: int = Field(default=100, ge=1, le=1_000)
    document_preview_rows: int = Field(default=20, ge=1, le=100)
    document_max_cell_characters: int = Field(default=10_000, ge=100, le=100_000)
    document_max_normalized_size_mb: int = Field(default=50, ge=1, le=500)
    document_chunk_max_characters: int = Field(default=1_500, ge=200, le=10_000)
    document_chunk_max_rows: int = Field(default=20, ge=1, le=100)
    document_max_chunks: int = Field(default=5_000, ge=1, le=50_000)
    embedding_dimensions: int = Field(default=768, ge=1, le=4_096)
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    # Reindexação automática do conhecimento estruturado (spec 0007). Sem
    # worker, desligue para voltar ao modo manual (status `pending` + botão).
    structured_index_auto_enabled: bool = True
    # Recuperação de reindexação órfã (E4): `queued` sem andar e `indexing`
    # parado além do limite do actor (600 s) voltam para a fila.
    structured_index_queued_grace_seconds: int = Field(default=120, ge=10, le=86_400)
    structured_index_indexing_stale_seconds: int = Field(default=900, ge=60, le=86_400)

    # AI Engine / Playground. São limites técnicos globais do MVP, não
    # franquias comerciais. O Playground não persiste nem envia mensagens.
    ai_retrieval_top_k: int = Field(default=5, ge=1, le=20)
    ai_retrieval_min_score: float = Field(default=0.35, ge=-1.0, le=1.0)
    ai_structured_max_items: int = Field(default=10, ge=1, le=50)
    ai_context_max_characters: int = Field(default=12_000, ge=6_000, le=100_000)
    ai_answer_max_characters: int = Field(default=5_000, ge=200, le=20_000)

    # Histórico operacional. A retenção fica preparada para o futuro job de
    # exportação/expurgo; o limite de mensagem já é aplicado na ingestão.
    conversation_message_max_characters: int = Field(default=10_000, ge=100, le=100_000)
    conversation_retention_days: int = Field(default=180, ge=30, le=3_650)
    ai_conversation_history_max_messages: int = Field(default=10, ge=0, le=50)
    ai_conversation_processing_lease_seconds: int = Field(default=120, ge=30, le=900)
    conversation_outbox_lease_seconds: int = Field(default=120, ge=30, le=900)
    conversation_outbox_max_attempts: int = Field(default=5, ge=1, le=20)
    conversation_outbox_retry_base_seconds: int = Field(default=15, ge=1, le=3600)
    conversation_outbox_retry_max_seconds: int = Field(default=900, ge=1, le=86_400)
    conversation_outbox_batch_size: int = Field(default=50, ge=1, le=500)
    channel_delivery_mode: Literal[
        "disabled",
        "simulated",
        "zernio_manual",
        "zernio_auto",
    ] = "disabled"

    # E-mail (Resend). Sem chave, o sistema usa um remetente de console (dev):
    # o fluxo funciona ponta a ponta e o link do convite vai para o log.
    resend_api_key: str = ""
    resend_webhook_secret: str = ""
    email_from: str = "GuildBox <no-reply@guildbox.local>"
    email_reply_to: str = ""

    # Zernio — a chave segue reservada; o segredo já protege o webhook inbound.
    zernio_api_key: str = ""
    zernio_webhook_secret: str = ""
    zernio_base_url: str = "https://zernio.com/api/v1"
    zernio_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    zernio_connect_callback_url: str = ""
    zernio_send_enabled: bool = False
    zernio_webhook_max_body_bytes: int = Field(default=262_144, ge=1_024, le=2_097_152)

    # Frontend — base para montar links enviados por e-mail (ex.: convites).
    frontend_url: str = "http://localhost:5173"

    # Convites de Operator (BR-003): validade do link.
    invitation_expire_hours: int = 168  # 7 dias

    @model_validator(mode="after")
    def _enforce_offline_profile(self) -> "Settings":
        if self.network_profile != "offline":
            return self
        violations = _offline_violations(self)
        if violations:
            raise ValueError(
                "perfil offline: destinos externos ou integrações reais configurados em "
                + ", ".join(violations)
            )
        return self

    @property
    def embedding_space(self) -> str:
        """Identidade do espaço vetorial gravada em `embedding_model` (spec 0010).

        O nome sozinho não identifica pesos nem servidores. A identidade inclui
        provedor, endpoint, modelo, dimensões e revisão configurada pelo operador.
        O modo legado exige confirmação explícita da compatibilidade histórica.
        """
        provider = self.embedding_provider.strip().lower()
        model = self.embedding_model_name.strip()
        revision = self.embedding_space_revision.strip()
        if self.embedding_legacy_space and provider == "ollama" and not revision:
            return model
        endpoint = (
            self.openai_compatible_embedding_base_url.strip()
            or self.openai_compatible_base_url
            if provider == "openai_compatible" else self.ollama_embedding_base_url
        )
        payload = json.dumps(
            [provider, canonical_endpoint(endpoint), model, self.embedding_dimensions, revision],
            ensure_ascii=False, separators=(",", ":"),
        )
        return f"{provider}:{hashlib.sha256(payload.encode()).hexdigest()}"

    @property
    def embedding_model_name(self) -> str:
        """Modelo de embeddings do provedor selecionado."""
        if self.embedding_provider.strip().lower() == "openai_compatible":
            return self.openai_compatible_embedding_model
        return self.ollama_embedding_model

    @property
    def effective_redis_url(self) -> str:
        """Prioriza Upstash quando configurado e mantém Redis local como fallback."""
        return self.upstash_redis_url.strip() or self.redis_url


def _database_is_local(url: str) -> bool:
    try:
        parsed = make_url(url)
    except Exception:
        return False
    if parsed.get_backend_name() != "postgresql":
        return False
    # libpq may replace host via hostaddr or a service definition.
    if {"hostaddr", "service", "servicefile"}.intersection(parsed.query):
        return False
    hosts: list[str] = []
    if parsed.host:
        hosts.append(parsed.host)
    query_host = parsed.query.get("host")
    if isinstance(query_host, tuple):
        hosts.extend(query_host)
    elif query_host:
        hosts.append(query_host)
    if not hosts:
        return True  # socket Unix padrão do libpq
    # Caminho absoluto = socket Unix; nomes precisam ser loopback.
    return all(host.startswith("/") or is_loopback_host(host) for host in hosts)


def _redis_is_local(url: str) -> bool:
    if url.strip().startswith("unix://"):
        return True
    return not offline_violations_for_url(url, "REDIS_URL")


def _offline_violations(settings: "Settings") -> list[str]:
    violations: list[str] = []
    for name in ("ollama_base_url", "ollama_embedding_base_url"):
        violations += offline_violations_for_url(getattr(settings, name), name.upper())
    for name in (
        "agent_router_base_url",
        "scheduling_agent_v2_base_url",
        "openai_compatible_base_url",
        "openai_compatible_embedding_base_url",
    ):
        value = getattr(settings, name)
        if value.strip():
            violations += offline_violations_for_url(value, name.upper())
    if not _database_is_local(settings.database_url):
        violations.append("DATABASE_URL")
    if not _redis_is_local(settings.redis_url):
        violations.append("REDIS_URL")
    if settings.upstash_redis_url.strip():
        violations.append("UPSTASH_REDIS_URL")
    if settings.s3_endpoint_url.strip():
        violations.append("S3_ENDPOINT_URL")
    if settings.document_storage_backend != "local":
        violations.append("DOCUMENT_STORAGE_BACKEND")
    if settings.channel_delivery_mode not in {"disabled", "simulated"}:
        violations.append("CHANNEL_DELIVERY_MODE")
    if settings.zernio_send_enabled:
        violations.append("ZERNIO_SEND_ENABLED")
    if settings.zernio_api_key.strip():
        violations.append("ZERNIO_API_KEY")
    if settings.resend_api_key.strip():
        violations.append("RESEND_API_KEY")
    return violations


@lru_cache
def get_settings() -> Settings:
    """Retorna as Settings em cache (lidas uma única vez por processo)."""
    return Settings()
