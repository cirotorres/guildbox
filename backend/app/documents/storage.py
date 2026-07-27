"""Abstração de armazenamento dos binários de Documents."""

import os
import uuid
from pathlib import Path
from typing import Protocol


class DocumentStorageError(RuntimeError):
    """Falha interna ao gravar ou remover um objeto."""


class DocumentStorage(Protocol):
    backend_name: str

    def put(self, key: str, content: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalDocumentStorage:
    """Storage local atômico, restrito ao diretório configurado."""

    backend_name = "local"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def put(self, key: str, content: bytes) -> None:
        target = self._safe_path(key)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("xb") as file_handle:
                file_handle.write(content)
                file_handle.flush()
                os.fsync(file_handle.fileno())
            os.replace(temporary, target)
        except OSError as exc:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise DocumentStorageError("Não foi possível armazenar o documento.") from exc

    def delete(self, key: str) -> None:
        try:
            self._safe_path(key).unlink(missing_ok=True)
        except OSError as exc:
            raise DocumentStorageError("Não foi possível remover o documento.") from exc

    def get(self, key: str) -> bytes:
        try:
            return self._safe_path(key).read_bytes()
        except OSError as exc:
            raise DocumentStorageError("Não foi possível ler o documento.") from exc

    def _safe_path(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root):
            raise DocumentStorageError("Chave de armazenamento inválida.")
        return target
