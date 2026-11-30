# Phase 5: Research Evaluation

## Summary

Add a reproducible evaluation pipeline for retrieval quality and OCR accuracy. Real benchmark numbers must come from the project's ground-truth dataset and are not fabricated by this implementation.

## Requirements

| REQ ID | Requirement |
|--------|-------------|
| REQ-501 | Compare BM25, dense, and hybrid-plus-reranker retrieval. |
| REQ-502 | Report Precision@5, Recall@5, MRR, and average latency. |
| REQ-503 | Measure OCR character and word error rates. |
| REQ-504 | Validate ground-truth query-answer datasets. |
| REQ-505 | Emit machine-readable and spreadsheet-readable reports. |

## Implementation

### 1. Retrieval strategies

- Extend [rag.py](/home/himanshu/idp-platform/backend/app/services/rag.py) with BM25, dense, and hybrid strategy modes.
- Run BM25, dense, and hybrid-plus-reranker in [evaluate_retrieval.py](/home/himanshu/idp-platform/backend/scripts/evaluate_retrieval.py).

### 2. Metrics and datasets

- Implement P@5, R@5, MRR, CER, and WER in [metrics.py](/home/himanshu/idp-platform/backend/app/evaluation/metrics.py).
- Validate ground-truth JSON with [dataset.py](/home/himanshu/idp-platform/backend/app/evaluation/dataset.py).

### 3. Reports

- Write JSON and CSV reports with [report.py](/home/himanshu/idp-platform/backend/app/evaluation/report.py).

## Tasks

- [x] T001 [Plan:1.1] Add retrieval strategy selection to `backend/app/services/rag.py`.
- [x] T002 [Plan:1.1] Add BM25, dense, and hybrid reranker benchmark execution to `backend/scripts/evaluate_retrieval.py`.
- [x] T003 [Plan:2.1] Add P@5, R@5, MRR, CER, and WER metrics to `backend/app/evaluation/metrics.py`.
- [x] T004 [Plan:2.1] Add ground-truth dataset validation to `backend/app/evaluation/dataset.py`.
- [x] T005 [Plan:3.1] Add JSON/CSV report generation to `backend/app/evaluation/report.py`.
- [x] T006 [Plan:3.1] Add focused Phase 5 tests and run Phase 4 regression tests.
- [x] T007 [Plan:3.1] Add an authenticated dashboard for pilot retrieval results.

## Requirement Mapping

| REQ ID | Plan Items | Implementation Evidence |
|--------|------------|-------------------------|
| REQ-501 | 1.1 | `backend/app/services/rag.py`, `backend/scripts/evaluate_retrieval.py` |
| REQ-502 | 1.1, 3.1 | retrieval script and report modules |
| REQ-503 | 2.1 | `backend/app/evaluation/metrics.py` |
| REQ-504 | 2.1 | `backend/app/evaluation/dataset.py`, example dataset |
| REQ-505 | 3.1 | `backend/app/evaluation/report.py`, `backend/app/api/evaluation.py`, `frontend/app/evaluation/page.tsx` |

## Evaluation Status

A pilot run used the 11-query, manually labeled blueprint dataset at `backend/evaluation-dataset.blueprint-smoke.json` against indexed document 13. The machine-readable and CSV reports are in `backend/evaluation-results-blueprint-smoke/`.

| Strategy | Precision@5 | Recall@5 | MRR | Average latency |
|----------|-------------|----------|-----|-----------------|
| BM25 | 0.182 | 0.909 | 0.818 | 28 ms |
| Dense | 0.200 | 1.000 | 0.773 | 162 ms |
| Hybrid + reranker | 0.182 | 0.909 | 0.864 | 10,529 ms |

Latency is steady-state after one unmeasured warm-up query per strategy; model initialization is excluded, and answer generation is not included. BM25 no longer computes an unused dense embedding for its query.

These are pilot results, not the final research benchmark: the blueprint calls for 50 ground-truth query-answer pairs from university handbooks. The current 11-question set is based on the blueprint itself. OCR CER/WER functions exist, but no paired clean-reference/noisy-OCR evaluation corpus was supplied; the blueprint's Ragas/faithfulness evaluation also remains outstanding. The authenticated `/evaluation` dashboard displays this pilot and is linked from the document library.
