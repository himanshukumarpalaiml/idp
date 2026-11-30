from app.evaluation.metrics import (
    character_error_rate,
    mean,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    word_error_rate,
)
from app.evaluation.dataset import EvaluationDatasetError, load_dataset
from app.core.database import SessionLocal
from app.models import Document, User
from scripts.evaluate_retrieval import check_qdrant, validate_ground_truth


def test_retrieval_metrics():
    relevant = ["chunk-2", "chunk-4"]
    retrieved = ["chunk-1", "chunk-2", "chunk-3", "chunk-4"]
    assert precision_at_k(relevant, retrieved, 5) == 0.5
    assert recall_at_k(relevant, retrieved, 5) == 1.0
    assert reciprocal_rank(relevant, retrieved) == 0.5
    assert mean([0.2, 0.4]) == 0.30000000000000004


def test_cer_and_wer():
    assert character_error_rate("abc", "abc") == 0.0
    assert word_error_rate("biology course", "biology course") == 0.0
    assert word_error_rate("biology course", "biology") == 0.5
    assert character_error_rate("", "") == 0.0


def test_load_dataset(tmp_path):
    dataset = tmp_path / "queries.json"
    dataset.write_text(
        '{"queries":[{"question":"How many credits?","relevant_chunk_ids":["chunk-1"],"document_id":12,"answer":"4"}]}',
        encoding="utf-8",
    )
    rows = load_dataset(dataset)
    assert rows[0]["question"] == "How many credits?"
    assert rows[0]["relevant_chunk_ids"] == ["chunk-1"]


def test_load_dataset_rejects_invalid_rows(tmp_path):
    dataset = tmp_path / "queries.json"
    dataset.write_text('{"queries":[{"question":"","relevant_chunk_ids":[]}]}', encoding="utf-8")
    try:
        load_dataset(dataset)
    except EvaluationDatasetError:
        pass
    else:
        raise AssertionError("Invalid dataset should raise EvaluationDatasetError")


def test_qdrant_preflight_reports_missing_collection(monkeypatch):
    from types import SimpleNamespace

    client = SimpleNamespace(
        get_collections=lambda: SimpleNamespace(collections=[]),
        close=lambda: None,
    )
    monkeypatch.setattr("scripts.evaluate_retrieval.qdrant_client", lambda: client)

    try:
        check_qdrant(user_id=1, document_id=12)
    except SystemExit as exc:
        assert "does not exist" in str(exc)
        assert "index the selected document" in str(exc)
    else:
        raise AssertionError("Missing collection should stop the evaluation")


def test_qdrant_preflight_reports_document_without_vectors(monkeypatch):
    from types import SimpleNamespace

    client = SimpleNamespace(
        get_collections=lambda: SimpleNamespace(
            collections=[SimpleNamespace(name="document_chunks_v1")]
        ),
        count=lambda **_kwargs: SimpleNamespace(count=0),
        close=lambda: None,
    )
    monkeypatch.setattr("scripts.evaluate_retrieval.qdrant_client", lambda: client)

    try:
        check_qdrant(user_id=1, document_id=12)
    except SystemExit as exc:
        assert "No Qdrant vectors are indexed for document 12" in str(exc)
    else:
        raise AssertionError("An unindexed document should stop the evaluation")


def test_ground_truth_rejects_placeholder_chunk_id():
    rows = [{"document_id": 12, "relevant_chunk_ids": ["placeholder"]}]
    try:
        validate_ground_truth(rows, document_id=12, known_chunk_ids={"real-chunk"})
    except SystemExit as exc:
        assert "Replace placeholder IDs" in str(exc)
    else:
        raise AssertionError("Unknown ground-truth IDs should stop evaluation")


def test_ground_truth_rejects_mismatched_document_id():
    rows = [{"document_id": 13, "relevant_chunk_ids": ["real-chunk"]}]
    try:
        validate_ground_truth(rows, document_id=12, known_chunk_ids={"real-chunk"})
    except SystemExit as exc:
        assert "targets document 13" in str(exc)
    else:
        raise AssertionError("A mismatched document ID should stop evaluation")


def test_blueprint_pilot_report_is_authenticated_and_document_scoped(client, tmp_path, monkeypatch):
    report_path = tmp_path / "retrieval-results.json"
    registered = client.post(
        "/api/v1/auth/register",
        json={"name": "Evaluation User", "email": "evaluation@example.edu", "password": "handbook1"},
    )
    assert registered.status_code == 201
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "evaluation@example.edu", "password": "handbook1"},
    ).json()["access_token"]

    with SessionLocal() as db:
        user = db.query(User).filter_by(email="evaluation@example.edu").one()
        document = Document(
            user_id=user.id,
            filename="blueprint.pdf",
            file_path="/tmp/blueprint.pdf",
            status="ready",
        )
        db.add(document)
        db.flush()
        document_id = document.id
        db.commit()
    report_path.write_text(
        f'{{"document_id":{document_id},"query_count":1,"latency_method":"steady_state","strategies":{{}}}}',
        encoding="utf-8",
    )
    monkeypatch.setattr("app.api.evaluation.PILOT_REPORT_PATH", report_path)

    path = "/api/v1/evaluation/blueprint-pilot"
    assert client.get(path).status_code == 401
    response = client.get(path, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["latency_method"] == "steady_state"

    other_user = client.post(
        "/api/v1/auth/register",
        json={"name": "Other User", "email": "other-evaluation@example.edu", "password": "handbook1"},
    )
    assert other_user.status_code == 201
    other_token = client.post(
        "/api/v1/auth/login",
        json={"email": "other-evaluation@example.edu", "password": "handbook1"},
    ).json()["access_token"]
    hidden = client.get(path, headers={"Authorization": f"Bearer {other_token}"})
    assert hidden.status_code == 404
