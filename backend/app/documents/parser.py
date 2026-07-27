"""Parser determinístico de documentos tabulares para JSONL normalizado."""

import csv
import io
import json
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook


class DocumentParsingError(ValueError):
    """Conteúdo legível como arquivo, mas inválido para normalização."""


@dataclass(frozen=True)
class ParsedDocument:
    normalized_content: bytes
    row_count: int
    column_count: int
    sheet_count: int
    schema_summary: dict
    preview: list[dict]


def normalize_header(value: object, position: int) -> str:
    raw = "" if value is None else str(value).strip()
    normalized = unicodedata.normalize("NFKD", raw)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", normalized.lower()).strip("_")
    return normalized or f"coluna_{position}"


def unique_headers(values: Sequence[object]) -> list[tuple[str, str]]:
    headers: list[tuple[str, str]] = []
    occurrences: dict[str, int] = {}
    for position, value in enumerate(values, start=1):
        source = "" if value is None else str(value).strip()
        base = normalize_header(value, position)
        occurrences[base] = occurrences.get(base, 0) + 1
        suffix = occurrences[base]
        key = base if suffix == 1 else f"{base}_{suffix}"
        headers.append((source or f"Coluna {position}", key))
    return headers


def _json_value(value: object, max_cell_characters: int) -> object:
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    text = str(value)
    if len(text) > max_cell_characters:
        raise DocumentParsingError(
            f"Uma célula excede o limite de {max_cell_characters} caracteres."
        )
    return text


def _inferred_type(value: object) -> str:
    if value is None or value == "":
        return "empty"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float | Decimal):
        return "decimal"
    if isinstance(value, datetime | date):
        return "date"
    text = str(value).strip()
    lowered = text.casefold()
    if lowered in {"true", "false", "sim", "não", "nao"}:
        return "boolean"
    if re.fullmatch(r"[-+]?\d+", text):
        return "integer"
    if re.fullmatch(r"[-+]?\d+[.,]\d+", text):
        return "decimal"
    try:
        date.fromisoformat(text)
    except ValueError:
        return "text"
    return "date"


def _merge_type(current: str | None, observed: str) -> str | None:
    if observed == "empty":
        return current
    if current is None or current == observed:
        return observed
    if {current, observed} <= {"integer", "decimal"}:
        return "decimal"
    return "mixed"


def _trim_row(row: Sequence[object]) -> list[object]:
    values = list(row)
    while values and values[-1] is None:
        values.pop()
    return values


def _process_sheet(
    *,
    name: str,
    rows: Iterable[Sequence[object]],
    preview: list[dict],
    preview_limit: int,
    max_rows: int,
    max_cell_characters: int,
    output: io.BytesIO,
    max_output_bytes: int,
) -> tuple[dict, int, int]:
    iterator = iter(rows)
    header_values: list[object] | None = None
    header_row_number = 0
    for row_number, row in enumerate(iterator, start=1):
        candidate = _trim_row(row)
        if candidate and any(value not in (None, "") for value in candidate):
            header_values = candidate
            header_row_number = row_number
            break
    if header_values is None:
        raise DocumentParsingError(f"A planilha '{name}' está vazia.")
    if len(header_values) > 1_000:
        raise DocumentParsingError(f"A planilha '{name}' possui colunas em excesso.")

    headers = unique_headers(header_values)
    inferred: list[str | None] = [None] * len(headers)
    row_count = 0
    for source_row_number, row in enumerate(iterator, start=header_row_number + 1):
        values = list(row[: len(headers)])
        values.extend([None] * (len(headers) - len(values)))
        if not any(value not in (None, "") for value in values):
            continue
        row_count += 1
        if row_count > max_rows:
            raise DocumentParsingError(f"O documento excede o limite de {max_rows} linhas.")
        data: dict[str, object] = {}
        for index, ((_, key), value) in enumerate(zip(headers, values, strict=True)):
            normalized_value = _json_value(value, max_cell_characters)
            data[key] = normalized_value
            inferred[index] = _merge_type(inferred[index], _inferred_type(value))
        record = {"sheet": name, "row_number": source_row_number, "data": data}
        serialized = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        if output.tell() + len(serialized) > max_output_bytes:
            raise DocumentParsingError("O conteúdo normalizado excede o limite técnico.")
        output.write(serialized)
        if len(preview) < preview_limit:
            preview.append(record)

    columns = [
        {
            "source": source,
            "key": key,
            "inferred_type": inferred[index] or "empty",
        }
        for index, (source, key) in enumerate(headers)
    ]
    return {"name": name, "row_count": row_count, "columns": columns}, row_count, len(headers)


def _csv_rows(content: bytes) -> Iterator[list[str]]:
    decoded = content.decode("utf-8-sig")
    dialect = csv.Sniffer().sniff(decoded[:8192], delimiters=",;")
    yield from csv.reader(io.StringIO(decoded), dialect)


def parse_document(
    content: bytes,
    extension: str,
    *,
    preview_limit: int,
    max_rows: int,
    max_cell_characters: int,
    max_output_bytes: int,
) -> ParsedDocument:
    preview: list[dict] = []
    output = io.BytesIO()
    summaries: list[dict] = []
    total_rows = 0
    max_columns = 0

    try:
        if extension == "csv":
            sources = [("CSV", _csv_rows(content))]
            workbooks = None
        elif extension == "xlsx":
            workbook = load_workbook(
                io.BytesIO(content), read_only=True, data_only=True, keep_links=False
            )
            workbooks = workbook
            sources = [
                (sheet.title, sheet.iter_rows(values_only=True))
                for sheet in workbook.worksheets
            ]
        else:
            raise DocumentParsingError("Formato não suportado pelo parser.")

        for name, rows in sources:
            summary, row_count, column_count = _process_sheet(
                name=name,
                rows=rows,
                preview=preview,
                preview_limit=preview_limit,
                max_rows=max_rows - total_rows,
                max_cell_characters=max_cell_characters,
                output=output,
                max_output_bytes=max_output_bytes,
            )
            summaries.append(summary)
            total_rows += row_count
            max_columns = max(max_columns, column_count)
    except (csv.Error, UnicodeDecodeError, OSError, ValueError) as exc:
        if isinstance(exc, DocumentParsingError):
            raise
        raise DocumentParsingError("Não foi possível interpretar o documento.") from exc
    finally:
        if "workbooks" in locals() and workbooks is not None:
            workbooks.close()

    return ParsedDocument(
        normalized_content=output.getvalue(),
        row_count=total_rows,
        column_count=max_columns,
        sheet_count=len(summaries),
        schema_summary={"sheets": summaries},
        preview=preview,
    )
