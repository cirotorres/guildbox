"""Fixtures de teste.

Os testes de integração usam o mesmo Postgres de desenvolvimento. Antes de
cada teste as tabelas são limpas (TRUNCATE ... CASCADE), garantindo
isolamento sem recriar o schema a cada vez. O database é obrigatoriamente
separado do desenvolvimento para que a suíte nunca apague dados do piloto.

Pré-requisito: `alembic upgrade head` já aplicado no banco de dev.

A suíte não depende do `.env` local: as variáveis que mudam roteamento,
provedores ou entrega são fixadas abaixo antes de importar `app`, e qualquer
chamada não mockada a um provedor de IA falha rápido sem sair para a rede.
"""

import hashlib
import math
import os
import random
from pathlib import Path

import httpx
import pytest
from dotenv import load_dotenv

# Sobrescrevem o `.env`: com chave real, V2 ou classificadores ligados a suíte
# chamaria provedores externos e o resultado variaria por máquina.
PINNED_TEST_ENVIRONMENT = {
    "OLLAMA_API_KEY": "test-key",
    "OLLAMA_CHAT_MODEL": "test-chat",
    "OLLAMA_BASE_URL": "http://ollama.test",
    "OLLAMA_EMBEDDING_BASE_URL": "http://ollama.test",
    "OLLAMA_EMBEDDING_API_KEY": "",
    "INTENT_CLASSIFIER_ENABLED": "false",
    "INTENT_CLASSIFIER_BASE_URL": "",
    "INTENT_CLASSIFIER_API_KEY": "",
    "INTENT_EMBEDDINGS_ENABLED": "false",
    "APPOINTMENT_EXTRACTOR_ENABLED": "false",
    "APPOINTMENT_EXTRACTOR_BASE_URL": "",
    "APPOINTMENT_EXTRACTOR_API_KEY": "",
    "SCHEDULING_ENGINE_VERSION": "v1",
    "AGENT_ROUTER": "llm",
    "AGENT_ROUTER_BASE_URL": "",
    "AGENT_ROUTER_API_KEY": "",
    "AGENT_ROUTER_THINK": "",
    "SCHEDULING_AGENT_V2_BASE_URL": "",
    "SCHEDULING_AGENT_V2_API_KEY": "",
    "CHANNEL_DELIVERY_MODE": "disabled",
    "PLAN_LIMITS_ENABLED": "false",
    # A suíte não depende de Redis/worker; testes da 0007 ligam com monkeypatch.
    "STRUCTURED_INDEX_AUTO_ENABLED": "false",
    # Mesmos valores do `.env.example`: sem chave nem envio real da Zernio.
    "ZERNIO_API_KEY": "",
    "ZERNIO_WEBHOOK_SECRET": "",
    "ZERNIO_SEND_ENABLED": "false",
    "ZERNIO_CONNECT_CALLBACK_URL": "",
    "RESEND_API_KEY": "",
    # Porta local fechada: `.send()` não alcança um Redis/worker real.
    "REDIS_URL": "redis://127.0.0.1:9/0",
    "UPSTASH_REDIS_URL": "",
}

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
os.environ.update(PINNED_TEST_ENVIRONMENT)
development_database_url = os.environ.get("DATABASE_URL", "").strip()
test_database_url = os.environ.get("DATABASE_URL_TEST", "").strip()
if not test_database_url:
    raise RuntimeError("DATABASE_URL_TEST é obrigatório para executar a suíte.")
if test_database_url == development_database_url:
    raise RuntimeError("DATABASE_URL_TEST deve ser diferente de DATABASE_URL.")
os.environ["DATABASE_URL"] = test_database_url
os.environ["APP_ENV"] = "test"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.ai import provider as ai_provider  # noqa: E402
from app.ai import retrieval  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.documents import indexing as document_indexing  # noqa: E402
from app.knowledge import structured_indexing  # noqa: E402
from app.main import app  # noqa: E402


def _refuse_network(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("rede bloqueada nos testes", request=request)


@pytest.fixture(autouse=True, scope="session")
def block_provider_network():
    """Provedor sem transporte injetado falha como `AIProviderError`, sem rede."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            ai_provider, "default_transport", lambda: httpx.MockTransport(_refuse_network)
        )
        yield


class DeterministicEmbeddingProvider:
    """Vetor unitário derivado do hash do texto; textos iguais, vetores iguais."""

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    def embed(self, inputs):
        values = [inputs] if isinstance(inputs, str) else list(inputs)
        return [self._vector(value) for value in values]

    def _vector(self, text_value: str) -> list[float]:
        seed = hashlib.sha256(text_value.encode("utf-8")).digest()
        rng = random.Random(seed)
        raw = [rng.gauss(0.0, 1.0) for _ in range(self.dimensions)]
        norm = math.sqrt(sum(value * value for value in raw)) or 1.0
        return [value / norm for value in raw]


@pytest.fixture(autouse=True)
def fake_embeddings(request, monkeypatch):
    """Embeddings determinísticos, exceto em testes do contrato de falha real."""
    if request.node.get_closest_marker("real_embedding_contract"):
        return
    provider = DeterministicEmbeddingProvider(get_settings().embedding_dimensions)
    for module in (retrieval, structured_indexing, document_indexing):
        monkeypatch.setattr(module, "get_embedding_provider", lambda: provider)


class DefaultFakePlanner:
    """Planner fake padrão da suíte: toda mensagem vai para `answer`.

    Testes que dependem de outra rota instalam o próprio planner fake
    (`monkeypatch.setattr(planner, "build_router_provider", ...)`).
    """

    def chat(self, messages, *, response_format=None, tools=None):
        from app.ai.provider import AICompletion, AICompletionUsage

        return AICompletion(
            content='{"route": "answer", "confidence": 1.0}',
            provider="fake",
            model="fake-planner",
            usage=AICompletionUsage(),
        )


@pytest.fixture(autouse=True)
def fake_planner(monkeypatch):
    from app.agent_runtime import planner

    monkeypatch.setattr(planner, "build_router_provider", lambda _settings: DefaultFakePlanner())


@pytest.fixture(autouse=True)
def clean_database(request) -> None:
    """Zera as tabelas de domínio antes de cada teste."""
    if request.node.get_closest_marker("no_db"):
        return
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE companies CASCADE"))


@pytest.fixture
def client():
    """Fecha o portal/thread do TestClient antes da limpeza do próximo teste."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
