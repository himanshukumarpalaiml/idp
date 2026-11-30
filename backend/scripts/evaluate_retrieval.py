from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from qdrant_client import models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.core.config import settings
from app.core.database import SessionLocal
from app.evaluation.dataset import load_dataset
from app.evaluation.metrics import mean, precision_at_k, recall_at_k, reciprocal_rank
from app.evaluation.report import write_report
from app.models import Document, DocumentChunk
from app.services.rag import retrieve_candidates, rerank_candidates
from app.services.vector_index import qdrant_client


def validate_ground_truth(
    rows: list[dict],
    document_id: int,
    known_chunk_ids: set[str],
) -> None:
    for index, row in enumerate(rows, start=1):
        if row.get("document_id") is not None and row["document_id"] != document_id:
            raise SystemExit(
                f"Query {index} targets document {row['document_id']}, but "
                f"--document-id is {document_id}."
            )
        relevant_ids = row["relevant_chunk_ids"]
        if not relevant_ids:
            raise SystemExit(f"Query {index} has no relevant chunk IDs; ground truth is required.")
        unknown_ids = set(relevant_ids) - known_chunk_ids
        if unknown_ids:
            raise SystemExit(
                f"Query {index} references chunk IDs not stored for document {document_id}: "
                f"{', '.join(sorted(unknown_ids))}. Replace placeholder IDs with verified chunk IDs."
            )


def check_qdrant(user_id: int, document_id: int) -> None:
    client = qdrant_client()
    try:
        collection_names = {item.name for item in client.get_collections().collections}
        if settings.qdrant_collection not in collection_names:
            raise SystemExit(
                f"Qdrant collection {settings.qdrant_collection!r} does not exist at "
                f"{settings.qdrant_url}. Start Qdrant, then index the selected document before evaluation."
            )
        count = client.count(
            collection_name=settings.qdrant_collection,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)),
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    ),
                ]
            ),
            exact=True,
        ).count
    except (ResponseHandlingException, UnexpectedResponse) as exc:
        raise SystemExit(
            f"Cannot reach Qdrant at {settings.qdrant_url}: {exc}. "
            "Start Qdrant and verify its /healthz endpoint before running the evaluation."
        ) from exc
    finally:
        client.close()
    if count == 0:
        raise SystemExit(
            f"No Qdrant vectors are indexed for document {document_id} (user {user_id}). "
            "Finish document ingestion and vector indexing, then rerun the evaluation."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate BM25, dense, and hybrid retrieval.")
    parser.add_argument("dataset", help="JSON file containing ground-truth queries")
    parser.add_argument("--document-id", type=int, required=True)
    parser.add_argument("--output", default="evaluation-results")
    args = parser.parse_args()

    rows = load_dataset(args.dataset)
    if not rows:
        raise SystemExit("Evaluation dataset contains no queries.")

    with SessionLocal() as db:
        document = db.get(Document, args.document_id)
        if document is None:
            raise SystemExit(f"Document {args.document_id} not found.")
        user_id = document.user_id
        known_chunk_ids = {
            chunk_id
            for (chunk_id,) in db.query(DocumentChunk.id)
            .filter(DocumentChunk.document_id == args.document_id)
            .all()
        }
    if not known_chunk_ids:
        raise SystemExit(
            f"Document {args.document_id} has no extracted chunks in the database. "
            "Reprocess the document before running retrieval evaluation."
        )
    validate_ground_truth(rows, args.document_id, known_chunk_ids)
    check_qdrant(user_id, args.document_id)

    strategies = {
        "bm25": [],
        "dense": [],
        "hybrid_reranker": [],
    }
    latencies = {name: [] for name in strategies}
    query_results = []

    warmup_row = rows[0]
    for strategy_name in strategies:
        retrieval_strategy = "hybrid" if strategy_name == "hybrid_reranker" else strategy_name
        candidates = retrieve_candidates(
            warmup_row["question"],
            user_id,
            args.document_id,
            limit=30,
            strategy=retrieval_strategy,
        )
        if strategy_name == "hybrid_reranker":
            rerank_candidates(warmup_row["question"], candidates, limit=5)

    for row in rows:
        query_strategies = {}
        for strategy_name in ("bm25", "dense", "hybrid_reranker"):
            retrieval_strategy = "hybrid" if strategy_name == "hybrid_reranker" else strategy_name
            started = time.perf_counter()
            candidates = retrieve_candidates(
                row["question"],
                user_id,
                args.document_id,
                limit=30,
                strategy=retrieval_strategy,
            )
            if strategy_name == "hybrid_reranker":
                candidates = rerank_candidates(row["question"], candidates, limit=5)
            latencies[strategy_name].append((time.perf_counter() - started) * 1000)
            retrieved_ids = [
                str(candidate["payload"].get("chunk_id", candidate["id"]))
                for candidate in candidates[:5]
            ]
            strategies[strategy_name].append(retrieved_ids)
            relevant_ids = set(row["relevant_chunk_ids"])
            query_strategies[strategy_name] = {
                "latency_ms": latencies[strategy_name][-1],
                "relevant_retrieved": sum(chunk_id in relevant_ids for chunk_id in retrieved_ids),
                "reciprocal_rank": reciprocal_rank(row["relevant_chunk_ids"], retrieved_ids),
                "retrieved": [
                    {
                        "chunk_id": chunk_id,
                        "rank": rank,
                        "is_relevant": chunk_id in relevant_ids,
                    }
                    for rank, chunk_id in enumerate(retrieved_ids, start=1)
                ],
            }
        query_results.append(
            {
                "question": row["question"],
                "answer": row.get("answer"),
                "relevant_chunk_ids": row["relevant_chunk_ids"],
                "strategies": query_strategies,
            }
        )

    report_strategies = {}
    for strategy_name, retrievals in strategies.items():
        precision = [
            precision_at_k(row["relevant_chunk_ids"], retrieval, 5)
            for row, retrieval in zip(rows, retrievals, strict=True)
        ]
        recall = [
            recall_at_k(row["relevant_chunk_ids"], retrieval, 5)
            for row, retrieval in zip(rows, retrievals, strict=True)
        ]
        ranks = [
            reciprocal_rank(row["relevant_chunk_ids"], retrieval)
            for row, retrieval in zip(rows, retrievals, strict=True)
        ]
        report_strategies[strategy_name] = {
            "precision_at_5": mean(precision),
            "recall_at_5": mean(recall),
            "mrr": mean(ranks),
            "avg_latency_ms": mean(latencies[strategy_name]) if latencies[strategy_name] else 0.0,
        }

    report = {
        "document_id": args.document_id,
        "query_count": len(rows),
        "latency_method": "steady_state; one unmeasured warm-up query per strategy",
        "strategies": report_strategies,
        "queries": query_results,
    }
    json_path, csv_path = write_report(Path(args.output), report)
    print(f"Wrote {json_path}")
    print(f"Wrote {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
