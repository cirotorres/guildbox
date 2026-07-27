"""Fundação de Documents: upload local, segurança e isolamento multi-tenant."""

import hashlib
import io
import json
import uuid
import zipfile
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import text

from app.core.database import engine
from app.documents import processing, service
from app.documents.storage import DocumentStorageError, LocalDocumentStorage


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _signup(client: TestClient, email: str, company: str) -> dict:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": company,
            "owner_name": "Dono",
            "email": email,
            "password": "supersecret",
        },
    )
    assert response.status_code == 201
    return response.json()


def _create_base(client: TestClient, token: str, name: str = "Documentos") -> dict:
    response = client.post(
        "/api/v1/knowledge/bases",
        json={"name": name},
        headers=_auth(token),
    )
    assert response.status_code == 201
    return response.json()


def _upload_csv(
    client: TestClient,
    token: str,
    base_id: str,
    *,
    filename: str = "catalogo.csv",
    content: bytes = b"nome,preco\nCaneca,39.90\n",
):
    return client.post(
        f"/api/v1/knowledge/bases/{base_id}/documents",
        files={"file": (filename, content, "text/csv")},
        headers=_auth(token),
    )


def _xlsx_bytes(sheet_count: int = 1) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as workbook:
        workbook.writestr("[Content_Types].xml", "<Types />")
        workbook.writestr("xl/workbook.xml", "<workbook />")
        for index in range(1, sheet_count + 1):
            workbook.writestr(
                f"xl/worksheets/sheet{index}.xml",
                '<worksheet><sheetData><row r="1" /></sheetData></worksheet>',
            )
    return output.getvalue()


def _real_xlsx_bytes() -> bytes:
    output = io.BytesIO()
    workbook = Workbook()
    products = workbook.active
    products.title = "Produtos"
    products.append(["Nome do Produto", "Preço (R$)", "Disponível"])
    products.append(["Caneca", 39.9, True])
    services = workbook.create_sheet("Serviços")
    services.append(["Serviço", "Data"])
    services.append(["Consultoria", date(2026, 7, 21)])
    workbook.save(output)
    workbook.close()
    return output.getvalue()


@pytest.fixture(autouse=True)
def isolated_document_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    storage = LocalDocumentStorage(tmp_path)
    monkeypatch.setattr(service, "get_document_storage", lambda: storage)
    return storage


def _invite_operator(client: TestClient, owner_token: str) -> str:
    email = "operator@example.com"
    invited = client.post(
        "/api/v1/companies/invitations",
        json={"email": email},
        headers=_auth(owner_token),
    )
    assert invited.status_code == 201
    with engine.begin() as connection:
        invitation_token = connection.execute(
            text("SELECT token FROM invitations WHERE email = :email"),
            {"email": email},
        ).scalar_one()
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={
            "token": invitation_token,
            "name": "Operador",
            "password": "operatorpass",
        },
    )
    assert accepted.status_code == 201
    return accepted.json()["access_token"]


def test_owner_uploads_csv_and_lists_safe_metadata(
    client: TestClient, isolated_document_storage: LocalDocumentStorage
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    content = b"nome;preco\nCaneca;39.90\n"

    response = _upload_csv(
        client,
        token,
        knowledge_base["id"],
        filename="../catalogo.csv",
        content=content,
    )

    assert response.status_code == 201
    document = response.json()
    assert document["original_filename"] == "catalogo.csv"
    assert document["file_extension"] == "csv"
    assert document["size_bytes"] == len(content)
    assert document["checksum_sha256"] == hashlib.sha256(content).hexdigest()
    assert document["status"] == "uploaded"
    assert "storage_key" not in document
    assert "storage_backend" not in document

    with engine.begin() as connection:
        storage_key = connection.execute(
            text("SELECT storage_key FROM documents WHERE id = :id"),
            {"id": document["id"]},
        ).scalar_one()
        content_version = connection.execute(
            text("SELECT content_version FROM knowledge_bases WHERE id = :id"),
            {"id": knowledge_base["id"]},
        ).scalar_one()
    assert (isolated_document_storage.root / storage_key).read_bytes() == content
    assert content_version == 2

    listed = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents",
        headers=_auth(token),
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [document["id"]]
    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}",
        headers=_auth(token),
    )
    assert fetched.status_code == 200


def test_owner_uploads_valid_xlsx(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)

    response = client.post(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents",
        files={
            "file": (
                "catalogo.xlsx",
                _xlsx_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_auth(token),
    )

    assert response.status_code == 201
    assert response.json()["file_extension"] == "xlsx"


def test_rejects_invalid_format_content_and_limits(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    url = f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents"

    invalid_extension = client.post(
        url,
        files={"file": ("dados.pdf", b"fake", "application/pdf")},
        headers=_auth(token),
    )
    assert invalid_extension.status_code == 400

    invalid_csv = client.post(
        url,
        files={"file": ("dados.csv", b"sem-separador", "text/csv")},
        headers=_auth(token),
    )
    assert invalid_csv.status_code == 400

    invalid_xlsx = client.post(
        url,
        files={"file": ("dados.xlsx", b"not-a-zip", "application/zip")},
        headers=_auth(token),
    )
    assert invalid_xlsx.status_code == 400

    too_many_sheets = client.post(
        url,
        files={
            "file": (
                "dados.xlsx",
                _xlsx_bytes(sheet_count=21),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_auth(token),
    )
    assert too_many_sheets.status_code == 400

    too_large = _upload_csv(
        client,
        token,
        knowledge_base["id"],
        content=b"a,b\n" + b"x,y\n" * (10 * 1024 * 1024 // 4),
    )
    assert too_large.status_code == 400


def test_operator_reads_but_cannot_upload_or_archive(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    owner_token = signup["access_token"]
    knowledge_base = _create_base(client, owner_token)
    document = _upload_csv(client, owner_token, knowledge_base["id"]).json()
    operator_token = _invite_operator(client, owner_token)

    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents",
        headers=_auth(operator_token),
    ).status_code == 200
    assert client.get(
        f"/api/v1/knowledge/documents/{document['id']}",
        headers=_auth(operator_token),
    ).status_code == 200
    assert _upload_csv(
        client, operator_token, knowledge_base["id"]
    ).status_code == 403
    assert client.patch(
        f"/api/v1/knowledge/documents/{document['id']}/archive",
        headers=_auth(operator_token),
    ).status_code == 403


def test_documents_are_tenant_isolated(client: TestClient) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    signup_b = _signup(client, "b@example.com", "Loja B")
    base_a = _create_base(client, signup_a["access_token"], "Base A")
    base_b = _create_base(client, signup_b["access_token"], "Base B")
    document_a = _upload_csv(
        client, signup_a["access_token"], base_a["id"]
    ).json()

    assert client.get(
        f"/api/v1/knowledge/documents/{document_a['id']}",
        headers=_auth(signup_b["access_token"]),
    ).status_code == 404
    assert client.patch(
        f"/api/v1/knowledge/documents/{document_a['id']}/archive",
        headers=_auth(signup_b["access_token"]),
    ).status_code == 404
    assert client.get(
        f"/api/v1/knowledge/bases/{base_b['id']}/documents",
        headers=_auth(signup_b["access_token"]),
    ).json() == []
    assert _upload_csv(
        client, signup_b["access_token"], base_a["id"]
    ).status_code == 404


def test_archive_is_idempotent_and_retains_binary(
    client: TestClient, isolated_document_storage: LocalDocumentStorage
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    document = _upload_csv(client, token, knowledge_base["id"]).json()
    with engine.begin() as connection:
        storage_key = connection.execute(
            text("SELECT storage_key FROM documents WHERE id = :id"),
            {"id": document["id"]},
        ).scalar_one()

    first = client.patch(
        f"/api/v1/knowledge/documents/{document['id']}/archive",
        headers=_auth(token),
    )
    second = client.patch(
        f"/api/v1/knowledge/documents/{document['id']}/archive",
        headers=_auth(token),
    )

    assert first.status_code == 200
    assert first.json()["status"] == "archived"
    assert first.json()["archived_at"] is not None
    assert second.status_code == 200
    assert (isolated_document_storage.root / storage_key).exists()
    assert client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents",
        headers=_auth(token),
    ).json() == []
    archived = client.get(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents?include_archived=true",
        headers=_auth(token),
    ).json()
    assert [item["id"] for item in archived] == [document["id"]]
    with engine.begin() as connection:
        content_version = connection.execute(
            text("SELECT content_version FROM knowledge_bases WHERE id = :id"),
            {"id": knowledge_base["id"]},
        ).scalar_one()
    assert content_version == 3


def test_archived_base_rejects_new_upload(client: TestClient) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    archived = client.patch(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}",
        json={"status": "archived"},
        headers=_auth(token),
    )
    assert archived.status_code == 200

    response = _upload_csv(client, token, knowledge_base["id"])

    assert response.status_code == 409


def test_storage_failure_does_not_persist_metadata(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingStorage:
        backend_name = "local"

        def put(self, key: str, content: bytes) -> None:
            raise DocumentStorageError("falha simulada")

        def delete(self, key: str) -> None:
            raise AssertionError("não deveria remover algo que não foi salvo")

    monkeypatch.setattr(service, "get_document_storage", lambda: FailingStorage())
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)

    response = _upload_csv(client, token, knowledge_base["id"])

    assert response.status_code == 503
    with engine.begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM documents")).scalar_one() == 0


def test_local_storage_rejects_path_traversal(tmp_path: Path) -> None:
    storage = LocalDocumentStorage(tmp_path)

    with pytest.raises(DocumentStorageError, match="Chave de armazenamento inválida"):
        storage.put("../escape.csv", b"a,b\n1,2\n")

    assert not (tmp_path.parent / "escape.csv").exists()


def test_csv_processing_generates_preview_and_private_jsonl(
    client: TestClient,
    isolated_document_storage: LocalDocumentStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    content = (
        "Nome do Produto;Preço (R$);Disponível;Nome do Produto\n"
        "Caneca;39,90;Sim;Caneca branca\n"
        "Camiseta;59,90;Não;Camiseta preta\n"
    ).encode()
    document = _upload_csv(
        client, token, knowledge_base["id"], content=content
    ).json()
    dispatched: list[str] = []
    monkeypatch.setattr(
        service, "dispatch_processing", lambda document_id: dispatched.append(str(document_id))
    )

    queued = client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(token),
    )

    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert dispatched == [document["id"]]
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True

    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["status"] == "ready"
    assert fetched["processing_attempts"] == 1
    assert fetched["processed_at"] is not None

    preview = client.get(
        f"/api/v1/knowledge/documents/{document['id']}/preview",
        headers=_auth(token),
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["row_count"] == 2
    assert body["column_count"] == 4
    assert body["sheet_count"] == 1
    columns = body["schema_summary"]["sheets"][0]["columns"]
    assert [column["key"] for column in columns] == [
        "nome_do_produto",
        "preco_r",
        "disponivel",
        "nome_do_produto_2",
    ]
    assert [column["inferred_type"] for column in columns] == [
        "text",
        "decimal",
        "boolean",
        "text",
    ]
    assert body["rows"][0]["data"]["nome_do_produto"] == "Caneca"
    assert "normalized_storage_key" not in body

    with engine.begin() as connection:
        normalized_key = connection.execute(
            text(
                "SELECT normalized_storage_key FROM document_processing_results "
                "WHERE document_id = :document_id"
            ),
            {"document_id": document["id"]},
        ).scalar_one()
    normalized = (isolated_document_storage.root / normalized_key).read_text()
    records = [json.loads(line) for line in normalized.splitlines()]
    assert len(records) == 2
    assert records[1]["row_number"] == 3


def test_xlsx_processing_preserves_sheets_and_typed_values(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    uploaded = client.post(
        f"/api/v1/knowledge/bases/{knowledge_base['id']}/documents",
        files={
            "file": (
                "dados.xlsx",
                _real_xlsx_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_auth(token),
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    assert client.post(
        f"/api/v1/knowledge/documents/{document_id}/reprocess",
        headers=_auth(token),
    ).status_code == 202

    assert processing.process_document_by_id(uuid.UUID(document_id)) is True

    preview = client.get(
        f"/api/v1/knowledge/documents/{document_id}/preview",
        headers=_auth(token),
    ).json()
    assert preview["sheet_count"] == 2
    assert preview["row_count"] == 2
    assert [sheet["name"] for sheet in preview["schema_summary"]["sheets"]] == [
        "Produtos",
        "Serviços",
    ]
    assert preview["rows"][0]["data"]["preco_r"] == 39.9
    assert preview["rows"][1]["data"]["data"] == "2026-07-21T00:00:00"


def test_processing_failure_is_recorded_without_preview(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    content = f"nome,descricao\nProduto,{'x' * 10001}\n".encode()
    document = _upload_csv(
        client, token, knowledge_base["id"], content=content
    ).json()
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(token),
    )

    assert processing.process_document_by_id(uuid.UUID(document["id"])) is False

    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["status"] == "failed"
    assert "10000 caracteres" in fetched["error_message"]
    assert client.get(
        f"/api/v1/knowledge/documents/{document['id']}/preview",
        headers=_auth(token),
    ).status_code == 409


def test_reprocessing_replaces_old_artifact_and_is_idempotently_queued(
    client: TestClient,
    isolated_document_storage: LocalDocumentStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    document = _upload_csv(client, token, knowledge_base["id"]).json()
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    url = f"/api/v1/knowledge/documents/{document['id']}/reprocess"

    assert client.post(url, headers=_auth(token)).status_code == 202
    assert client.post(url, headers=_auth(token)).status_code == 409
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True
    with engine.begin() as connection:
        first_key = connection.execute(
            text(
                "SELECT normalized_storage_key FROM document_processing_results "
                "WHERE document_id = :document_id"
            ),
            {"document_id": document["id"]},
        ).scalar_one()
    assert (isolated_document_storage.root / first_key).exists()

    assert client.post(url, headers=_auth(token)).status_code == 202
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True
    with engine.begin() as connection:
        second_key = connection.execute(
            text(
                "SELECT normalized_storage_key FROM document_processing_results "
                "WHERE document_id = :document_id"
            ),
            {"document_id": document["id"]},
        ).scalar_one()
    assert second_key != first_key
    assert not (isolated_document_storage.root / first_key).exists()
    assert (isolated_document_storage.root / second_key).exists()


def test_preview_is_tenant_isolated_and_operator_cannot_reprocess(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    signup_a = _signup(client, "a@example.com", "Loja A")
    base_a = _create_base(client, signup_a["access_token"], "Base A")
    document = _upload_csv(
        client, signup_a["access_token"], base_a["id"]
    ).json()
    operator_token = _invite_operator(client, signup_a["access_token"])
    signup_b = _signup(client, "b@example.com", "Loja B")
    monkeypatch.setattr(service, "dispatch_processing", lambda _: None)
    assert client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(signup_a["access_token"]),
    ).status_code == 202
    assert processing.process_document_by_id(uuid.UUID(document["id"])) is True

    preview_url = f"/api/v1/knowledge/documents/{document['id']}/preview"
    assert client.get(preview_url, headers=_auth(operator_token)).status_code == 200
    assert client.get(
        preview_url, headers=_auth(signup_b["access_token"])
    ).status_code == 404
    assert client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(operator_token),
    ).status_code == 403


def test_dispatch_failure_marks_document_failed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    signup = _signup(client, "owner@example.com", "Loja A")
    token = signup["access_token"]
    knowledge_base = _create_base(client, token)
    document = _upload_csv(client, token, knowledge_base["id"]).json()

    def fail_dispatch(_: uuid.UUID) -> None:
        raise RuntimeError("Redis indisponível")

    monkeypatch.setattr(service, "dispatch_processing", fail_dispatch)
    response = client.post(
        f"/api/v1/knowledge/documents/{document['id']}/reprocess",
        headers=_auth(token),
    )

    assert response.status_code == 503
    fetched = client.get(
        f"/api/v1/knowledge/documents/{document['id']}", headers=_auth(token)
    ).json()
    assert fetched["status"] == "failed"
    assert fetched["error_message"] == "Não foi possível enfileirar o processamento."
