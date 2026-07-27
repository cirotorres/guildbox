"""Configuração do broker Dramatiq (Redis).

Centraliza o setup do broker para que os módulos de tasks apenas importem
daqui. A API nunca executa tarefas pesadas diretamente (doc 02).
"""

import dramatiq
from dramatiq.brokers.redis import RedisBroker

from app.core.config import get_settings

settings = get_settings()

broker = RedisBroker(url=settings.effective_redis_url)
dramatiq.set_broker(broker)
