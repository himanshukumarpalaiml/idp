import logging

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import Document, DocumentChunk, VectorIndexJob
from app.services.vector_index import index_chunks
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def enqueue_vector_index(document_id: int) -> str:
    return index_document.apply_async(args=[document_id]).id


@celery_app.task(name="app.workers.indexing.index_document")
def index_document(document_id: int) -> dict[str, int | str]:
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            raise ValueError(f"Document {document_id} does not exist.")
        job = db.get(VectorIndexJob, document_id)
        if job is None:
            job = VectorIndexJob(document_id=document_id, state="running")
            db.add(job)
        else:
            job.state = "running"
            job.error = None
        db.commit()

        chunks = list(
            db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.id))
        )
        indexed_count = index_chunks(chunks, document.user_id)
        job = db.get(VectorIndexJob, document_id)
        job.state = "ready"
        job.error = None
        job.indexed_chunks = indexed_count
        db.commit()
        return {"document_id": document_id, "indexed_chunks": indexed_count}
    except Exception as exc:
        db.rollback()
        document = db.get(Document, document_id)
        if document is not None:
            job = db.get(VectorIndexJob, document_id)
            if job is None:
                job = VectorIndexJob(document_id=document_id, state="failed")
                db.add(job)
            job.state = "failed"
            job.error = str(exc)
            db.commit()
        logger.exception("Vector indexing failed for document %s", document_id)
        raise
    finally:
        db.close()
