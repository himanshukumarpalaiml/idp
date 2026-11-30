from io import BytesIO
import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import Document, IngestionJob, User, VectorIndexJob
from app.schemas.document import DocumentOut, UploadResponse
from app.workers.ingestion import enqueue_ingestion
from app.workers.indexing import enqueue_vector_index
from app.services.vector_index import delete_document_vectors

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)


def stored_file(relative: str) -> Path:
    root = Path(settings.upload_dir).resolve()
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Stored file path is invalid")
    return path


def read_page_count(data: bytes) -> int:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password-protected PDFs are not supported")
        page_count = len(reader.pages)
    except HTTPException:
        raise
    except PdfReadError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not read this PDF") from None
    if page_count < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PDF has no pages")
    return page_count


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Document]:
    return list(
        db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())).all()
    )


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadResponse:
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are accepted")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is empty")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File exceeds the 25 MB limit")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are accepted")

    page_count = read_page_count(data)
    relative = f"{user.id}/{uuid4().hex}.pdf"
    destination = stored_file(relative)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)

    document = Document(
        user_id=user.id,
        filename=filename[-255:],
        file_path=relative,
        page_count=page_count,
        status="processing",
    )
    document.ingestion_job = IngestionJob(state="queued")
    db.add(document)
    try:
        db.commit()
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    db.refresh(document)
    error = None
    try:
        task_id = enqueue_ingestion(document.id)
        document.ingestion_job.task_id = task_id
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Could not queue ingestion for document %s", document.id)
        document = db.get(Document, document.id)
        if document is None or document.ingestion_job is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The document was stored, but its ingestion job could not be recorded.",
            ) from exc
        error = "Ingestion queue unavailable. Start Redis and retry this document."
        document.status = "failed"
        document.ingestion_job.state = "failed"
        document.ingestion_job.error = error
        db.commit()
    db.refresh(document)
    return UploadResponse(
        document_id=document.id,
        task_id=document.task_id,
        status=document.status,
        filename=document.filename,
        page_count=document.page_count,
        error=error or document.processing_error,
    )


@router.post("/{document_id}/retry", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def retry_ingestion(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadResponse:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if document.status == "processing":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Document ingestion is already running")

    job = document.ingestion_job
    if job is None:
        job = IngestionJob(document_id=document.id, state="queued")
        db.add(job)
        document.ingestion_job = job
    job.state = "queued"
    job.error = None
    document.status = "processing"
    db.commit()

    try:
        job.task_id = enqueue_ingestion(document.id)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Could not queue retry for document %s", document.id)
        document = db.get(Document, document_id)
        if document is None or document.ingestion_job is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The retry could not be recorded.",
            ) from exc
        error = "Ingestion queue unavailable. Start Redis and retry this document."
        document.status = "failed"
        document.ingestion_job.state = "failed"
        document.ingestion_job.error = error
        db.commit()
        return UploadResponse(
            document_id=document.id,
            task_id=None,
            status=document.status,
            filename=document.filename,
            page_count=document.page_count,
            error=error,
        )

    db.refresh(document)
    return UploadResponse(
        document_id=document.id,
        task_id=document.task_id,
        status=document.status,
        filename=document.filename,
        page_count=document.page_count,
    )


@router.post("/{document_id}/index/retry", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED)
def retry_vector_index(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if document.status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Document extraction must finish before indexing")
    if document.vector_index_job and document.vector_index_job.state in ("queued", "running"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vector indexing is already running")

    job = document.vector_index_job
    if job is None:
        job = VectorIndexJob(document_id=document.id, state="queued")
        db.add(job)
        document.vector_index_job = job
    else:
        job.state = "queued"
        job.error = None
    db.commit()

    try:
        job.task_id = enqueue_vector_index(document.id)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Could not queue vector indexing retry for document %s", document.id)
        document = db.get(Document, document_id)
        if document is None or document.vector_index_job is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The vector indexing retry could not be recorded.",
            ) from exc
        document.vector_index_job.state = "failed"
        document.vector_index_job.error = "Vector indexing queue unavailable. Start Redis and retry indexing."
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=document.vector_index_job.error,
        ) from exc

    db.refresh(document)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    path = stored_file(document.file_path)
    if document.vector_index_job is not None:
        try:
            delete_document_vectors(document_id)
        except Exception as exc:
            logger.exception("Could not delete vectors for document %s", document_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not remove this document from the vector index. Try again when Qdrant is available.",
            ) from exc
    db.delete(document)
    db.commit()
    path.unlink(missing_ok=True)
    return {"id": document_id, "detail": "Document deleted"}
