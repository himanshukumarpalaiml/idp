from app.core.database import SessionLocal
from app.core.config import settings
from app.models import ChatMessage, ChatSession, Document, User, VectorIndexJob
from app.services.rag import (
    FALLBACK_ANSWER,
    _format_citations,
    answer_question,
    generate_grounded_answer,
    rerank_candidates,
    retrieve_candidates,
)
from app.services.vector_index import build_points, ensure_collection


def register_and_token(client, email: str) -> str:
    created = client.post(
        "/api/v1/auth/register",
        json={"name": "Chat User", "email": email, "password": "handbook1", "role": "student"},
    )
    assert created.status_code == 201, created.text
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "handbook1"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_chat_is_scoped_and_answers_are_persisted(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.chat.answer_question",
        lambda _question, _user_id, _document_id: {
            "answer": "The requirement is four credits [handbook.pdf, Page 2].",
            "confidence_score": 0.91,
            "sources": [
                {
                    "chunk_id": "chunk-1",
                    "file_name": "handbook.pdf",
                    "page_number": 2,
                    "text": "Biology is four credits.",
                    "bounding_box": [1, 2, 3, 4],
                    "header_hierarchy": ["Courses"],
                }
            ],
        },
    )
    owner_token = register_and_token(client, "chat-owner@example.edu")
    other_token = register_and_token(client, "chat-other@example.edu")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    with SessionLocal() as db:
        owner = db.query(User).filter_by(email="chat-owner@example.edu").one()
        owner_id = owner.id
        document = Document(
            user_id=owner.id,
            filename="handbook.pdf",
            file_path="/tmp/handbook.pdf",
            status="ready",
        )
        db.add(document)
        db.flush()
        db.add(VectorIndexJob(document_id=document.id, state="ready", indexed_chunks=1))
        db.commit()
        document_id = document.id

    created_session = client.post(
        "/api/v1/chat/sessions",
        headers=owner_headers,
        json={"document_id": document_id},
    )
    assert created_session.status_code == 201, created_session.text
    session_id = created_session.json()["id"]

    question = client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        headers=owner_headers,
        json={"question": "How many credits?"},
    )
    assert question.status_code == 200, question.text
    assert question.json()["confidence_score"] == 0.91
    assert question.json()["sources_json"][0]["page_number"] == 2

    history = client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=owner_headers)
    assert len(history.json()) == 1
    assert history.json()[0]["question"] == "How many credits?"

    hidden = client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=other_headers)
    assert hidden.status_code == 404
    with SessionLocal() as db:
        assert db.query(ChatSession).filter_by(id=session_id).one().user_id == owner_id
        assert db.query(ChatMessage).filter_by(session_id=session_id).count() == 1


def test_chat_requires_a_ready_owned_and_indexed_document(client):
    token = register_and_token(client, "chat-pending@example.edu")
    headers = {"Authorization": f"Bearer {token}"}
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="chat-pending@example.edu").one()
        document = Document(
            user_id=user.id,
            filename="pending.pdf",
            file_path="/tmp/pending.pdf",
            status="processing",
        )
        db.add(document)
        db.commit()
        document_id = document.id

    response = client.post(
        "/api/v1/chat/sessions",
        headers=headers,
        json={"document_id": document_id},
    )
    assert response.status_code == 409


def test_citation_validation_rejects_unknown_source_markers():
    answer, sources = _format_citations("Unsupported [S2] claim.", [{"file_name": "notes.pdf", "page_number": 1}])
    assert answer == FALLBACK_ANSWER
    assert sources == []

    answer, sources = _format_citations(
        "Supported fact [S1].",
        [{"file_name": "notes.pdf", "page_number": 4}],
    )
    assert answer == "Supported fact [notes.pdf, Page 4]."
    assert len(sources) == 1


def test_citation_validation_formats_grouped_source_markers():
    answer, sources = _format_citations(
        "Experience is listed [S1, S2].",
        [
            {"file_name": "resume.pdf", "page_number": 1},
            {"file_name": "resume.pdf", "page_number": 2},
        ],
    )
    assert answer == "Experience is listed [resume.pdf, Page 1; resume.pdf, Page 2]."
    assert len(sources) == 2


def test_reranker_uses_cross_encoder_probability_without_applying_sigmoid_twice(monkeypatch):
    class StubReranker:
        def predict(self, _pairs, **_kwargs):
            return [0.8, 0.2]

    monkeypatch.setattr("app.services.rag.reranker_model", lambda: StubReranker())
    candidates = [
        {"id": "first", "payload": {"content_text": "first"}},
        {"id": "second", "payload": {"content_text": "second"}},
    ]

    ranked = rerank_candidates("question", candidates)

    assert [candidate["id"] for candidate in ranked] == ["first", "second"]
    assert [candidate["relevance_score"] for candidate in ranked] == [0.8, 0.2]


def test_answer_context_deduplicates_and_bounds_parent_passages(monkeypatch):
    candidates = [
        {
            "id": f"chunk-{index}",
            "payload": {
                "chunk_id": f"chunk-{index}",
                "parent_id": "parent-1" if index < 3 else f"parent-{index}",
                "parent_text": "x" * 2500,
                "content_text": "short",
                "file_name": "guide.pdf",
                "page_number": index,
            },
        }
        for index in range(1, 8)
    ]
    monkeypatch.setattr("app.services.rag.retrieve_candidates", lambda *_args: candidates)
    monkeypatch.setattr(
        "app.services.rag.rerank_candidates",
        lambda _question, _candidates, limit: [
            {**candidate, "relevance_score": 0.9} for candidate in _candidates[:limit]
        ],
    )
    captured = {}

    def fake_generate(question, sources):
        captured["sources"] = sources
        return "Grounded answer [S1]."

    monkeypatch.setattr("app.services.rag.generate_grounded_answer", fake_generate)

    result = answer_question("Summarize this document", user_id=1, document_id=2)

    assert result["answer"] == "Grounded answer [guide.pdf, Page 1]."
    assert len(captured["sources"]) == 4
    assert all(len(source["text"]) == 1600 for source in captured["sources"])


def test_grounded_answer_limits_generated_tokens(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"response": "Answer [S1]."}

    captured = {}

    def fake_post(_url, *, json, timeout):
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("app.services.rag.httpx.post", fake_post)
    answer = generate_grounded_answer(
        "Question",
        [{"file_name": "guide.pdf", "page_number": 1, "text": "Source text."}],
    )

    assert answer == "Answer [S1]."
    assert captured["json"]["options"]["num_predict"] == 512
    assert captured["timeout"] == 120


def test_hybrid_retrieval_filters_by_user_and_document(monkeypatch):
    import numpy as np
    from qdrant_client import QdrantClient

    monkeypatch.setattr(settings, "embedding_dimensions", 3)
    monkeypatch.setattr(settings, "qdrant_collection", "phase4_rag_test")

    class StubEmbeddings:
        def encode(self, _sentences, **_kwargs):
            return np.array([[1.0, 0.0, 0.0]])

        def get_sentence_embedding_dimension(self):
            return 3

    client = QdrantClient(":memory:")
    ensure_collection(client, 3)
    from app.models import DocumentChunk

    chunks = [
        DocumentChunk(
            id="92db93a6-fc88-4ee3-a87c-31d55b98c633",
            document_id=12,
            page_number=2,
            parent_id="6ad7b4c5-ddb1-42b9-b86a-67caa80bb425",
            content_text="biology course requirements",
            parent_text="Biology course requirements",
            token_count=3,
            bounding_box=[1, 2, 3, 4],
            header_hierarchy=[],
            file_name="handbook.pdf",
        ),
        DocumentChunk(
            id="d91fdbe9-52aa-45df-953e-231f1046bc6c",
            document_id=12,
            page_number=3,
            parent_id="a709714a-0ee6-4709-8c93-ed5c7757abdf",
            content_text="unrelated owner content",
            parent_text="Unrelated owner content",
            token_count=3,
            bounding_box=None,
            header_hierarchy=[],
            file_name="other.pdf",
        ),
    ]
    points = build_points(chunks, user_id=7, dense_vectors=[[1, 0, 0], [1, 0, 0]])
    points[1].payload["user_id"] = 8
    client.upsert(collection_name=settings.qdrant_collection, points=points, wait=True)
    monkeypatch.setattr("app.services.rag.embedding_model", lambda: StubEmbeddings())
    monkeypatch.setattr("app.services.rag.qdrant_client", lambda: client)

    results = retrieve_candidates("biology course", user_id=7, document_id=12)
    assert len(results) == 1
    assert results[0]["payload"]["file_name"] == "handbook.pdf"


def test_bm25_retrieval_does_not_encode_dense_question(monkeypatch):
    from types import SimpleNamespace

    def unexpected_embedding_model():
        raise AssertionError("BM25 retrieval should not load the dense embedding model")

    client = SimpleNamespace(
        query_points=lambda **_kwargs: SimpleNamespace(points=[]),
        close=lambda: None,
    )
    monkeypatch.setattr("app.services.rag.embedding_model", unexpected_embedding_model)
    monkeypatch.setattr("app.services.rag.qdrant_client", lambda: client)

    assert retrieve_candidates("exact keyword", user_id=7, document_id=12, strategy="bm25") == []


def test_low_reranker_confidence_returns_fallback_without_calling_llm(monkeypatch):
    monkeypatch.setattr(
        "app.services.rag.retrieve_candidates",
        lambda _question, _user_id, _document_id: [{"payload": {}, "id": "candidate"}],
    )
    monkeypatch.setattr(
        "app.services.rag.rerank_candidates",
        lambda _question, _candidates, limit: [{"relevance_score": 0.0004}],
    )

    def unexpected_llm_call(*_args):
        raise AssertionError("LLM should not be called")

    monkeypatch.setattr("app.services.rag.generate_grounded_answer", unexpected_llm_call)

    result = answer_question("Unrelated question", user_id=1, document_id=2)
    assert result == {"answer": FALLBACK_ANSWER, "confidence_score": 0.0004, "sources": []}
