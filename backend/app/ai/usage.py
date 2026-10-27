"""Persistência da telemetria de chat e gancho para a futura contabilização."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.ai.models import AIUsageOrigin, AIUsageRecord, AIUsageStatus
from app.ai.provider import AICompletion


def start(
    db: Session,
    *,
    company_id: uuid.UUID,
    agent_id: uuid.UUID,
    origin: AIUsageOrigin,
    provider: str,
    model: str,
    conversation_id: uuid.UUID | None = None,
    inbound_message_id: uuid.UUID | None = None,
    prompt_characters: int | None = None,
    evidence_count: int | None = None,
) -> AIUsageRecord:
    record = AIUsageRecord(
        company_id=company_id,
        agent_id=agent_id,
        conversation_id=conversation_id,
        inbound_message_id=inbound_message_id,
        origin=origin,
        status=AIUsageStatus.STARTED,
        provider=provider[:50],
        model=model[:255],
        started_at=datetime.now(UTC),
        prompt_characters=prompt_characters,
        evidence_count=evidence_count,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def succeed(
    db: Session,
    record: AIUsageRecord,
    completion: AICompletion,
    *,
    measured_duration_ms: int,
) -> AIUsageRecord:
    metrics = completion.usage
    record.status = AIUsageStatus.SUCCEEDED
    record.provider = completion.provider[:50]
    record.model = completion.model[:255]
    record.completed_at = datetime.now(UTC)
    record.measured_duration_ms = measured_duration_ms
    record.input_tokens = metrics.input_tokens
    record.output_tokens = metrics.output_tokens
    record.total_tokens = metrics.total_tokens
    record.provider_total_duration_ns = metrics.total_duration_ns
    record.provider_load_duration_ns = metrics.load_duration_ns
    record.provider_prompt_duration_ns = metrics.prompt_duration_ns
    record.provider_generation_duration_ns = metrics.generation_duration_ns
    db.commit()
    db.refresh(record)
    return record


def fail(
    db: Session,
    record: AIUsageRecord,
    *,
    failure_code: str,
    measured_duration_ms: int,
) -> AIUsageRecord:
    record.status = AIUsageStatus.FAILED
    record.completed_at = datetime.now(UTC)
    record.measured_duration_ms = measured_duration_ms
    record.failure_code = failure_code[:50]
    db.commit()
    db.refresh(record)
    return record


def link_outbound_message(
    db: Session, record_id: uuid.UUID, outbound_message_id: uuid.UUID
) -> None:
    record = db.get(AIUsageRecord, record_id)
    if record is None:
        return
    record.outbound_message_id = outbound_message_id
    db.commit()
