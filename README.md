# IDP & RAG Platform

Phases 1–4: PDF extraction and chunking, BGE hybrid search in Qdrant, document-grounded chat, local Ollama answers, citation checks, and low-confidence fallback.

PaddleOCR is optional for scanned PDFs. Chat requires the embedding runtime and a locally running Ollama model.

## Run locally

Install the base Python dependencies:

```bash
cd backend
python3 -m venv .venv  # skip if already created
.venv/bin/pip install -r requirements.txt
```

If Redis is installed from Ubuntu packages, start it with:

```bash
sudo apt update
sudo apt install redis-server
sudo systemctl enable --now redis-server
redis-cli ping
```

If you don't have sudo, the local Redis binary and runtime libraries can be run directly in a terminal:

```bash
mkdir -p "$HOME/.local/share/redis"
LD_LIBRARY_PATH="$HOME/.local/opt/redis/usr/lib/x86_64-linux-gnu" \
  "$HOME/.local/opt/redis/usr/bin/redis-server" \
  --bind 127.0.0.1 --port 6379 --protected-mode yes \
  --dir "$HOME/.local/share/redis" --appendonly yes
```

Run Qdrant locally in another terminal (the binary can be installed from the official guide linked below):

```bash
mkdir -p "$HOME/.local/share/qdrant/storage"
QDRANT__STORAGE__STORAGE_PATH="$HOME/.local/share/qdrant/storage" \
QDRANT__SERVICE__HOST=127.0.0.1 \
  "$HOME/.local/bin/qdrant" --disable-telemetry
```

Confirm both services respond:

```bash
LD_LIBRARY_PATH="$HOME/.local/opt/redis/usr/lib/x86_64-linux-gnu" \
  "$HOME/.local/opt/redis/usr/bin/redis-cli" ping
curl http://127.0.0.1:6333/healthz
```

Expected output: `PONG` and `healthz check passed`. Keep both service terminals running. Then run each app process in separate terminals:

```bash
cd backend
.venv/bin/celery -A app.workers.celery_app.celery_app worker --loglevel=INFO
```

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install  # skip if already installed
npm run dev
```

Open http://localhost:3000. API docs are at http://127.0.0.1:8000/docs. The browser calls the API directly so long-running local model responses are not cut off by the Next.js development proxy. For deployments where the API is not at `http://127.0.0.1:8000`, set `NEXT_PUBLIC_API_URL` to the API origin and include the frontend origin in the backend's `CORS_ORIGINS`.

## Qdrant vector indexing

Install the Linux Qdrant binary using the [official installation guide](https://qdrant.tech/documentation/guides/installation/) and run it locally (default HTTP endpoint `http://127.0.0.1:6333`). Docker is not required. Verify it responds before starting uploads:

```bash
curl http://127.0.0.1:6333/healthz
```

Set `QDRANT_URL` in `backend/.env` if your Qdrant server uses a different address. The Celery worker creates the `document_chunks_v1` collection on the first indexing job with 1024-dimensional cosine vectors and an IDF-weighted sparse vector. It downloads `BAAI/bge-large-en-v1.5` from Hugging Face the first time embeddings are generated; allow several GB of disk/cache space and adequate RAM. Override `EMBEDDING_MODEL` and `EMBEDDING_DIMENSIONS` together only when using a compatible model. The frontend shows the vector-index state and offers a retry for failed jobs.

The CPU embedding runtime is large, so it is installed separately. In the backend directory, run:

```bash
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements-embeddings.txt
```

The API and non-indexing features can still start without the embedding runtime; vector jobs will report that the optional package is missing.

## Document Q&A

Install [Ollama](https://ollama.com/download), start it, and download the default local model:

```bash
ollama pull qwen2.5:7b
```

By default the API expects Ollama at `http://127.0.0.1:11434`, uses `qwen2.5:7b`, and reranks with `BAAI/bge-reranker-large`. The reranker is fetched from Hugging Face when the first question is asked. Override these with `OLLAMA_URL`, `OLLAMA_MODEL`, `RERANKER_MODEL`, or `RERANKER_MIN_SCORE` in `backend/.env`. The reranker emits sigmoid probabilities; the default minimum is `0.001`. Once a PDF is fully processed and indexed, use **Ask** next to it in the document library. Chat sessions and cited answers are saved in PostgreSQL.

The Qdrant payload contains chunk text and the citation/filter metadata `document_id`, `user_id`, `page_number`, `bounding_box`, `header_hierarchy`, and `file_name`. Deleting a document removes its vectors before deleting its relational record.

## PostgreSQL

SQLite is the default if `DATABASE_URL` is unset. To use native PostgreSQL without Docker, create a database and user (one-time setup):

```bash
sudo -u postgres psql
```

At the `psql` prompt:

```sql
CREATE USER idp WITH PASSWORD 'idp';
CREATE DATABASE idp OWNER idp;
\q
```

Set this in `backend/.env`:

```env
DATABASE_URL=postgresql+psycopg://idp:idp@127.0.0.1:5432/idp
```

The API creates the tables on startup; `backend/sql/schema.sql` is the reference schema. Docker Compose is optional. Change the development credentials and use a strong `JWT_SECRET` before deploying or sharing a demo.

## Scanned PDF OCR

```bash
cd backend
.venv/bin/pip install -r requirements-ocr.txt
```

This installs PaddleOCR and its CPU runtime, which are significantly larger than the base dependencies. Digital PDFs work without the optional OCR installation.

## Tests

```bash
cd backend
.venv/bin/pytest
```

Uploads are queued for extraction; the worker stores page text/layout and parent-child chunks in PostgreSQL/SQLite. Failed jobs show an error in the library and can be retried. Each user only sees and deletes their own documents.

## Phase 5 research evaluation

A pilot retrieval benchmark is available for the indexed project blueprint (document 13). Its 11 hand-labeled questions and verified chunk IDs are a smoke test only; they are not the independent 50-query university-handbook benchmark described in the blueprint.

Sign in to the app and open **Evaluation** from the document library to view the benchmark dashboard. The report endpoint is authenticated and only returns the pilot report to the owner of the source document.

Run or refresh the pilot from the backend directory:

```bash
.venv/bin/python scripts/evaluate_retrieval.py evaluation-dataset.blueprint-smoke.json --document-id 13 --output evaluation-results-blueprint-smoke
```

The JSON and CSV pilot reports are in `backend/evaluation-results-blueprint-smoke/`. Latency is steady-state retrieval time after one unmeasured warm-up query per strategy; model initialization is excluded. On the current machine, BM25 averaged about 28 ms/query, dense retrieval about 162 ms/query, and hybrid retrieval plus reranking about 10.5 s/query. Treat these values as machine- and dataset-specific; the cross-encoder reranker is a substantial latency cost in this run. Answer-generation time is not included.

For research results, use a representative university-handbook corpus with at least 50 independently checked query-answer pairs and verified `relevant_chunk_ids`. The example dataset contains placeholders and is not valid ground truth. OCR CER/WER helpers are implemented, but measuring them requires paired clean reference text and OCR output; the blueprint pilot does not provide that corpus. The evaluator checks extracted chunks, matching Qdrant vectors, and ground-truth IDs before scoring, and uses the same document/user filters as production retrieval.
