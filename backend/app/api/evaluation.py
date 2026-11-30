import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import Document, User

PILOT_REPORT_PATH = (
    Path(__file__).resolve().parents[2]
    / "evaluation-results-blueprint-smoke"
    / "retrieval-results.json"
)

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("/blueprint-pilot")
def get_blueprint_pilot_report(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not PILOT_REPORT_PATH.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The blueprint pilot evaluation report has not been generated yet.",
        )

    report = json.loads(PILOT_REPORT_PATH.read_text(encoding="utf-8"))
    document = db.get(Document, report["document_id"])
    if document is None or document.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation report not found")
    return report
