from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import ChatMessage, ChatSession, Document, User, VectorIndexJob
from app.schemas.chat import ChatMessageOut, ChatQuestion, ChatSessionCreate, ChatSessionOut
from app.services.rag import answer_question

router = APIRouter(prefix="/chat", tags=["chat"])


def _owned_session(db: Session, session_id: int, user_id: int) -> ChatSession:
    chat_session = db.scalar(
        select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
    )
    if chat_session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found")
    return chat_session


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(
    document_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ChatSession]:
    query = select(ChatSession).where(ChatSession.user_id == user.id)
    if document_id is not None:
        query = query.where(ChatSession.document_id == document_id)
    return list(db.scalars(query.order_by(ChatSession.created_at.desc())).all())


@router.post("/sessions", response_model=ChatSessionOut, status_code=status.HTTP_201_CREATED)
def create_session(
    body: ChatSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChatSession:
    document = db.scalar(select(Document).where(Document.id == body.document_id, Document.user_id == user.id))
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    index_job = db.get(VectorIndexJob, document.id)
    if document.status != "ready" or index_job is None or index_job.state != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document processing and vector indexing must finish before chat is available",
        )
    chat_session = ChatSession(user_id=user.id, document_id=document.id, title=document.filename[:200])
    db.add(chat_session)
    db.commit()
    db.refresh(chat_session)
    return chat_session


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
def list_messages(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ChatMessage]:
    _owned_session(db, session_id, user.id)
    return list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        ).all()
    )


@router.post("/sessions/{session_id}/messages", response_model=ChatMessageOut)
def ask_question(
    session_id: int,
    body: ChatQuestion,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChatMessage:
    chat_session = _owned_session(db, session_id, user.id)
    try:
        result = answer_question(body.question.strip(), user.id, chat_session.document_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    message = ChatMessage(
        session_id=session_id,
        question=body.question.strip(),
        answer=result["answer"],
        confidence_score=result["confidence_score"],
        sources_json=result["sources"],
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
