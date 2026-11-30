from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

DocumentStatus = Literal["processing", "ready", "failed"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    page_count: int | None
    status: DocumentStatus
    created_at: datetime
    task_id: str | None = None
    processing_error: str | None = None
    vector_index_status: str | None = None
    vector_index_error: str | None = None


class UploadResponse(BaseModel):
    document_id: int
    task_id: str | None = None
    status: DocumentStatus
    filename: str
    page_count: int | None
    error: str | None = None
