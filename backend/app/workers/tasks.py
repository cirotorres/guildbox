"""Tarefas assíncronas processadas pelos workers."""

import uuid

import dramatiq

from app.channels.gateway import reconcile_pending_delivery_events
from app.conversations.outbox import drain_due_jobs, execute_job_by_id
from app.documents.indexing import index_document_by_id
from app.documents.processing import process_document_by_id
from app.knowledge import structured_indexing
from app.workers.broker import broker


@dramatiq.actor(max_retries=0, time_limit=120_000)
def process_document(document_id: str) -> None:
    """Normaliza um Document já marcado como queued."""
    process_document_by_id(uuid.UUID(document_id))


@dramatiq.actor(max_retries=0, time_limit=600_000)
def index_document(document_id: str) -> None:
    """Cria chunks e embeddings de um Document já normalizado."""
    index_document_by_id(uuid.UUID(document_id))


@dramatiq.actor(max_retries=0, time_limit=120_000)
def process_conversation_job(job_id: str) -> None:
    """Executa uma tentativa específica já persistida no outbox."""
    execute_job_by_id(uuid.UUID(job_id))


@dramatiq.actor(max_retries=0, time_limit=120_000)
def drain_conversation_outbox() -> None:
    """Varre um lote de jobs vencidos; agendamento pertence ao deploy."""
    drain_due_jobs()


@dramatiq.actor(max_retries=0, time_limit=120_000)
def reconcile_channel_delivery_events() -> None:
    """Reconcilia confirmações que chegaram antes da Message correspondente."""
    reconcile_pending_delivery_events()


@dramatiq.actor(max_retries=0, time_limit=600_000)
def index_structured_knowledge_base(knowledge_base_id: str) -> None:
    """Reindexa uma Base `queued`; ao terminar, varre órfãos (E4)."""
    try:
        structured_indexing.index_structured_knowledge_base_by_id(uuid.UUID(knowledge_base_id))
    finally:
        _sweep_orphan_reindex()


@dramatiq.actor(max_retries=0, time_limit=120_000)
def reconcile_structured_indexes() -> None:
    """Varredura limitada de reindexações órfãs de todas as Companies (E4)."""
    _sweep_orphan_reindex()


def _sweep_orphan_reindex() -> None:
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        structured_indexing.reconcile_structured_indexes(db)


class StructuredIndexRecovery(dramatiq.Middleware):
    """Ao subir o worker, dispara uma varredura de reindexações órfãs (E4)."""

    def after_worker_boot(self, broker, worker) -> None:
        reconcile_structured_indexes.send()


broker.add_middleware(StructuredIndexRecovery())
