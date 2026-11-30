from io import BytesIO

import fitz
import pytest
from pypdf import PdfWriter

from app.core.database import SessionLocal
from app.models import DocumentChunk, DocumentPage, VectorIndexJob
from app.services.pdf_ingestion import (
    ExtractedPage,
    _line_layout,
    _markdown_table,
    _sanitize_pdf_text,
    make_chunks,
)
from app.services.vector_index import build_points, ensure_collection, sparse_vector
from app.workers.ingestion import process_document
from app.workers.indexing import index_document


def pdf_bytes() -> bytes:
    pdf = fitz.open()
    for page_number in range(1, 3):
        page = pdf.new_page(width=300, height=300)
        page.insert_text((40, 60), f"Handbook page {page_number}: course requirements")
    return pdf.tobytes()


def blank_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def register(client, email="student@university.edu", role="student"):
    response = client.post(
        "/api/v1/auth/register",
        json={"name": "Asha Rao", "email": email, "password": "handbook1", "role": role},
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client, email="student@university.edu"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "handbook1"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_register_login_and_me(client):
    created = register(client)
    assert created["email"] == "student@university.edu"
    assert created["role"] == "student"
    assert "password" not in created

    duplicate = client.post(
        "/api/v1/auth/register",
        json={"name": "Asha Rao", "email": "student@university.edu", "password": "handbook1", "role": "student"},
    )
    assert duplicate.status_code == 409

    bad = client.post("/api/v1/auth/login", json={"email": "student@university.edu", "password": "wrong-pass"})
    assert bad.status_code == 401

    token = login(client)
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["name"] == "Asha Rao"


def test_registration_rejects_blank_name_and_overlong_password(client):
    blank_name = client.post(
        "/api/v1/auth/register",
        json={"name": "   ", "email": "blank@university.edu", "password": "handbook1", "role": "student"},
    )
    assert blank_name.status_code == 422

    overlong_password = client.post(
        "/api/v1/auth/register",
        json={"name": "Asha Rao", "email": "long@university.edu", "password": "x" * 73, "role": "student"},
    )
    assert overlong_password.status_code == 422


def test_upload_list_and_delete_are_scoped_to_the_owner(client, monkeypatch):
    monkeypatch.setattr("app.api.documents.enqueue_ingestion", lambda _document_id: "test-task-id")
    monkeypatch.setattr("app.workers.ingestion.enqueue_vector_index", lambda _document_id: "test-index-task")
    monkeypatch.setattr("app.api.documents.delete_document_vectors", lambda _document_id: None)
    register(client, email="owner@university.edu")
    register(client, email="other@university.edu", role="teacher")
    owner = login(client, "owner@university.edu")
    other = login(client, "other@university.edu")

    rejected = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {owner}"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert rejected.status_code == 400

    uploaded = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {owner}"},
        files={"file": ("handbook.pdf", pdf_bytes(), "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["page_count"] == 2
    assert body["status"] == "processing"
    assert body["task_id"] == "test-task-id"

    result = process_document.run(body["document_id"])
    assert result == {"document_id": body["document_id"], "pages": 2, "chunks": 2}

    listing = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {owner}"})
    assert listing.status_code == 200
    assert [item["filename"] for item in listing.json()] == ["handbook.pdf"]
    assert listing.json()[0]["status"] == "ready"
    assert listing.json()[0]["processing_error"] is None
    assert listing.json()[0]["vector_index_status"] == "queued"

    with SessionLocal() as db:
        pages = db.query(DocumentPage).filter_by(document_id=body["document_id"]).all()
        chunks = db.query(DocumentChunk).filter_by(document_id=body["document_id"]).all()
        assert [page.page_number for page in pages] == [1, 2]
        assert "course requirements" in pages[0].text
        assert chunks[0].content_text
        assert chunks[0].parent_text
        assert chunks[0].file_name == "handbook.pdf"
        assert chunks[0].bounding_box is not None

    hidden = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {other}"})
    assert hidden.json() == []

    missing = client.delete(f"/api/v1/documents/{body['document_id']}", headers={"Authorization": f"Bearer {other}"})
    assert missing.status_code == 404

    deleted = client.delete(f"/api/v1/documents/{body['document_id']}", headers={"Authorization": f"Bearer {owner}"})
    assert deleted.status_code == 200
    assert client.get("/api/v1/documents", headers={"Authorization": f"Bearer {owner}"}).json() == []


def test_parent_child_chunks_respect_configured_word_limits():
    page = ExtractedPage(
        page_number=3,
        text=" ".join(f"word{i}" for i in range(1500)),
        layout=[{"text": "Chapter 1", "bbox": [1, 2, 3, 4], "is_header": True}],
        tables_markdown=[],
    )
    chunks = make_chunks(page, document_id=7, filename="guide.pdf")
    assert len(chunks) == 12
    assert max(chunk["token_count"] for chunk in chunks) <= 128
    assert all(len(chunk["parent_text"].split()) <= 768 for chunk in chunks)
    assert all(chunk["page_number"] == 3 for chunk in chunks)
    assert all(chunk["header_hierarchy"] == ["Chapter 1"] for chunk in chunks)


def test_tables_are_serialized_as_markdown():
    assert _markdown_table([["Course", "Credits"], ["Biology", "4"]]) == (
        "| Course | Credits |\n| --- | --- |\n| Biology | 4 |"
    )


def test_pdf_text_sanitization_removes_postgres_unsupported_nul():
    assert _sanitize_pdf_text("course\x00 requirements") == "course requirements"
    assert _markdown_table([["Course\x00", "Credits"], ["Biology", "4"]]) == (
        "| Course | Credits |\n| --- | --- |\n| Biology | 4 |"
    )


def test_pdf_line_extraction_removes_nul_before_persisting():
    class FakePage:
        def get_text(self, _format):
            return {
                "blocks": [
                    {
                        "type": 0,
                        "bbox": [0, 0, 20, 10],
                        "lines": [
                            {
                                "bbox": [0, 0, 20, 10],
                                "spans": [
                                    {"text": "course\x00", "size": 10, "font": "Example\x00Font"}
                                ],
                            }
                        ],
                    }
                ]
            }

    layout = _line_layout(FakePage())
    assert layout[0]["text"] == "course"
    assert layout[0]["font"] == "ExampleFont"


def test_sparse_vectors_and_qdrant_payload_include_phase_3_fields(monkeypatch):
    first = sparse_vector("Biology course biology")
    second = sparse_vector("biology course biology")
    assert first.indices == second.indices
    assert first.values == second.values
    assert len(first.indices) == 2

    monkeypatch.setattr("app.core.config.settings.embedding_dimensions", 3)
    chunk = DocumentChunk(
        id="92db93a6-fc88-4ee3-a87c-31d55b98c633",
        document_id=12,
        page_number=2,
        parent_id="6ad7b4c5-ddb1-42b9-b86a-67caa80bb425",
        content_text="biology course",
        parent_text="Biology course requirements",
        token_count=2,
        bounding_box=[1, 2, 3, 4],
        header_hierarchy=["Biology"],
        file_name="handbook.pdf",
    )
    point = build_points([chunk], user_id=5, dense_vectors=[[0.1, 0.2, 0.3]])[0]
    assert point.id == chunk.id
    assert point.payload["document_id"] == 12
    assert point.payload["page_number"] == 2
    assert point.payload["bounding_box"] == [1, 2, 3, 4]
    assert point.payload["header_hierarchy"] == ["Biology"]
    assert point.payload["file_name"] == "handbook.pdf"
    assert point.payload["user_id"] == 5
    with pytest.raises(ValueError, match="expected 3"):
        build_points([chunk], user_id=5, dense_vectors=[[0.1, 0.2]])


def test_qdrant_collection_accepts_hybrid_points_and_payload(monkeypatch):
    from qdrant_client import QdrantClient

    monkeypatch.setattr("app.core.config.settings.embedding_dimensions", 3)
    monkeypatch.setattr("app.core.config.settings.qdrant_collection", "phase3_test_collection")
    client = QdrantClient(":memory:")
    try:
        ensure_collection(client, 3)
        chunk = DocumentChunk(
            id="92db93a6-fc88-4ee3-a87c-31d55b98c633",
            document_id=12,
            page_number=2,
            parent_id="6ad7b4c5-ddb1-42b9-b86a-67caa80bb425",
            content_text="biology course",
            parent_text="Biology course requirements",
            token_count=2,
            bounding_box=[1, 2, 3, 4],
            header_hierarchy=["Biology"],
            file_name="handbook.pdf",
        )
        point = build_points([chunk], user_id=5, dense_vectors=[[0.1, 0.2, 0.3]])[0]
        client.upsert(collection_name="phase3_test_collection", points=[point], wait=True)
        result = client.query_points(
            collection_name="phase3_test_collection",
            query=[0.1, 0.2, 0.3],
            using="dense",
            limit=1,
            with_payload=True,
        )
        assert len(result.points) == 1
        assert result.points[0].payload["page_number"] == 2
        assert result.points[0].payload["file_name"] == "handbook.pdf"
        sparse_result = client.query_points(
            collection_name="phase3_test_collection",
            query=sparse_vector("biology course"),
            using="sparse",
            limit=1,
            with_payload=True,
        )
        assert len(sparse_result.points) == 1
        assert sparse_result.points[0].payload["document_id"] == 12
    finally:
        client.close()


def test_index_task_persists_status_and_supports_retry(client, monkeypatch):
    monkeypatch.setattr("app.api.documents.enqueue_ingestion", lambda _document_id: "ingest-task")
    monkeypatch.setattr("app.api.documents.enqueue_vector_index", lambda _document_id: "retry-index-task")
    monkeypatch.setattr("app.workers.ingestion.enqueue_vector_index", lambda _document_id: "index-task")
    register(client, email="index@university.edu")
    token = login(client, "index@university.edu")
    uploaded = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("handbook.pdf", pdf_bytes(), "application/pdf")},
    )
    document_id = uploaded.json()["document_id"]
    process_document.run(document_id)

    monkeypatch.setattr("app.workers.indexing.index_chunks", lambda chunks, _user_id: len(chunks))
    result = index_document.run(document_id)
    assert result == {"document_id": document_id, "indexed_chunks": 2}

    listed = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {token}"})
    assert listed.json()[0]["vector_index_status"] == "ready"
    assert listed.json()[0]["vector_index_error"] is None
    with SessionLocal() as db:
        job = db.get(VectorIndexJob, document_id)
        assert job.indexed_chunks == 2

    def indexing_fails(_chunks, _user_id):
        raise ConnectionError("Qdrant unavailable")

    monkeypatch.setattr("app.workers.indexing.index_chunks", indexing_fails)
    with pytest.raises(ConnectionError, match="Qdrant unavailable"):
        index_document.run(document_id)

    retry = client.post(
        f"/api/v1/documents/{document_id}/index/retry",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert retry.status_code == 202
    assert retry.json()["vector_index_status"] == "queued"


def test_blank_pdf_failure_is_reported_in_library(client, monkeypatch):
    monkeypatch.setattr("app.api.documents.enqueue_ingestion", lambda _document_id: "test-task-id")

    def missing_ocr(_page):
        raise RuntimeError(
            "This PDF page has no embedded text. Install scanned-PDF OCR support with "
            "`.venv/bin/pip install -r requirements-ocr.txt`."
        )

    monkeypatch.setattr("app.services.pdf_ingestion._run_paddle_ocr", missing_ocr)
    register(client, email="ocr@university.edu")
    token = login(client, "ocr@university.edu")
    uploaded = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("scan.pdf", blank_pdf_bytes(), "application/pdf")},
    )
    assert uploaded.status_code == 201

    with pytest.raises(RuntimeError, match="requirements-ocr.txt"):
        process_document.run(uploaded.json()["document_id"])

    listing = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {token}"})
    assert listing.json()[0]["status"] == "failed"
    assert "requirements-ocr.txt" in listing.json()[0]["processing_error"]


def test_queue_failure_is_visible_and_can_be_retried(client, monkeypatch):
    def unavailable(_document_id):
        raise ConnectionError("Redis unavailable")

    monkeypatch.setattr("app.api.documents.enqueue_ingestion", unavailable)
    register(client, email="retry@university.edu")
    token = login(client, "retry@university.edu")
    uploaded = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("handbook.pdf", pdf_bytes(), "application/pdf")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["status"] == "failed"
    assert "Start Redis" in uploaded.json()["error"]

    monkeypatch.setattr("app.api.documents.enqueue_ingestion", lambda _document_id: "retry-task-id")
    retried = client.post(
        f"/api/v1/documents/{uploaded.json()['document_id']}/retry",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert retried.status_code == 202
    assert retried.json()["status"] == "processing"
    assert retried.json()["task_id"] == "retry-task-id"
