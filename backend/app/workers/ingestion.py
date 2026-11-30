import logging
from pathlib import Path

from celery.result import AsyncResult
from sqlalchemy import delete

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Document, DocumentChunk, DocumentPage, IngestionJob, VectorIndexJob
from app.services.pdf_ingestion import extract_pdf, make_chunks
from app.workers.celery_app import celery_app
from app.workers.indexing import enqueue_vector_index

logger = logging.getLogger(__name__)


def enqueue_ingestion(document_id: int) -> str:
    result: AsyncResult = process_document.apply_async(args=[document_id])
    return result.id


@celery_app.task(name="app.workers.ingestion.process_document")
def process_document(document_id: int) -> dict[str, int | str]:
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            raise ValueError(f"Document {document_id} does not exist.")
        job = db.get(IngestionJob, document_id)
        if job is None:
            job = IngestionJob(document_id=document_id, state="running")
            db.add(job)
        else:
            job.state = "running"
            job.error = None
        document.status = "processing"
        db.commit()

        root = Path(settings.upload_dir).resolve()
        path = (root / document.file_path).resolve()
        if root not in path.parents or not path.is_file():
            raise FileNotFoundError("The uploaded PDF could not be found in storage.")
        pages = extract_pdf(path)

        db.execute(delete(DocumentPage).where(DocumentPage.document_id == document_id))
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        chunk_count = 0
        for page in pages:
            db.add(
                DocumentPage(
                    document_id=document_id,
                    page_number=page.page_number,
                    text=page.text,
                    layout_json=page.layout,
                    tables_markdown=page.tables_markdown,
                )
            )
            chunks = make_chunks(page, document_id, document.filename)
            chunk_count += len(chunks)
            db.add_all(DocumentChunk(**chunk) for chunk in chunks)

        document.page_count = len(pages)
        document.status = "ready"
        job.state = "completed"
        job.error = None
        vector_job = db.get(VectorIndexJob, document_id)
        if vector_job is None:
            vector_job = VectorIndexJob(document_id=document_id, state="queued")
            db.add(vector_job)
        else:
            vector_job.state = "queued"
            vector_job.error = None
        db.commit()
        try:
            vector_job.task_id = enqueue_vector_index(document_id)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Could not queue vector indexing for document %s", document_id)
            vector_job = db.get(VectorIndexJob, document_id)
            if vector_job is not None:
                vector_job.state = "failed"
                vector_job.error = "Vector indexing queue unavailable. Start Redis and retry indexing."
                db.commit()
        return {"document_id": document_id, "pages": len(pages), "chunks": chunk_count}
    except Exception as exc:
        db.rollback()
        document = db.get(Document, document_id)
        if document is not None:
            document.status = "failed"
            job = db.get(IngestionJob, document_id)
            if job is None:
                job = IngestionJob(document_id=document_id)
                db.add(job)
            job.state = "failed"
            job.error = str(exc)
            db.commit()
        logger.exception("Document ingestion failed for document %s", document_id)
        raise
    finally:
        db.close()
