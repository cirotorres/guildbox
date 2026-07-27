"""Tarefas assíncronas processadas pelos workers."""

import uuid

import dramatiq

from app.channels.gateway import reconcile_pending_delivery_events
from app.conversations.outbox import drain_due_jobs, execute_job_by_id
from app.documents.indexing import index_document_by_id
from app.documents.processing import process_document_by_id
from app.workers.broker import broker as _broker  # noqa: F401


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
