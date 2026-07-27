"""Criação determinística de chunks tabulares rastreáveis a partir do JSONL."""

import json
from dataclasses import dataclass


class ChunkingError(ValueError):
    pass


@dataclass(frozen=True)
class ChunkDraft:
    chunk_index: int
    sheet_name: str
    source_row_start: int
    source_row_end: int
    content: str


def _record_text(record: dict) -> str:
    data = record.get("data")
    if not isinstance(data, dict):
        raise ChunkingError("Registro normalizado inválido.")
    parts = [f"{key}: {value}" for key, value in data.items() if value not in (None, "")]
    return " | ".join(parts) or "linha vazia"


def build_chunks(
    normalized_content: bytes,
    *,
    max_characters: int,
    max_rows: int,
    max_chunks: int,
) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    current_sheet: str | None = None
    current_lines: list[str] = []
    row_start = 0
    row_end = 0

    def flush() -> None:
        nonlocal current_lines, row_start, row_end
        if not current_lines or current_sheet is None:
            return
        content = f"Planilha: {current_sheet}\n" + "\n".join(current_lines)
        chunks.append(
            ChunkDraft(
                chunk_index=len(chunks),
                sheet_name=current_sheet,
                source_row_start=row_start,
                source_row_end=row_end,
                content=content,
            )
        )
        if len(chunks) > max_chunks:
            raise ChunkingError(f"O documento excede o limite de {max_chunks} chunks.")
        current_lines = []
        row_start = 0
        row_end = 0

    for raw_line in normalized_content.splitlines():
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ChunkingError("JSONL normalizado inválido.") from exc
        sheet = record.get("sheet")
        row_number = record.get("row_number")
        if not isinstance(sheet, str) or not isinstance(row_number, int):
            raise ChunkingError("Origem do registro normalizado inválida.")
        line = f"Linha {row_number}: {_record_text(record)}"
        candidate_size = len(f"Planilha: {sheet}\n") + sum(
            len(item) + 1 for item in [*current_lines, line]
        )
        if current_lines and (
            sheet != current_sheet
            or len(current_lines) >= max_rows
            or candidate_size > max_characters
        ):
            flush()
        if len(line) + len(f"Planilha: {sheet}\n") > max_characters:
            raise ChunkingError("Uma linha normalizada excede o tamanho máximo do chunk.")
        current_sheet = sheet
        current_lines.append(line)
        row_start = row_start or row_number
        row_end = row_number
    flush()
    if not chunks:
        raise ChunkingError("O documento não possui linhas para indexação.")
    return chunks
