from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class EvaluationDatasetError(ValueError):
    pass


def load_dataset(path: str | Path) -> list[dict[str, Any]]:
    dataset_path = Path(path)
    if not dataset_path.exists():
        raise EvaluationDatasetError(f"Evaluation dataset not found: {dataset_path}")
    try:
        payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvaluationDatasetError(f"Evaluation dataset is not valid JSON: {exc}") from exc

    queries = payload.get("queries") if isinstance(payload, dict) else None
    if not isinstance(queries, list):
        raise EvaluationDatasetError("Evaluation dataset must contain a 'queries' array.")

    validated = []
    for index, row in enumerate(queries, start=1):
        if not isinstance(row, dict):
            raise EvaluationDatasetError(f"Query {index} must be an object.")
        question = row.get("question")
        relevant_chunk_ids = row.get("relevant_chunk_ids")
        if not isinstance(question, str) or not question.strip():
            raise EvaluationDatasetError(f"Query {index} has no non-empty 'question'.")
        if not isinstance(relevant_chunk_ids, list) or not all(
            isinstance(chunk_id, str) and chunk_id for chunk_id in relevant_chunk_ids
        ):
            raise EvaluationDatasetError(
                f"Query {index} must contain a 'relevant_chunk_ids' string array."
            )
        validated.append(
            {
                "question": question.strip(),
                "relevant_chunk_ids": relevant_chunk_ids,
                "document_id": row.get("document_id"),
                "answer": row.get("answer"),
            }
        )
    return validated
