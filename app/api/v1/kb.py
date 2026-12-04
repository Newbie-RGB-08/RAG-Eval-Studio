"""知识库接口（PRD API #2/#3）。"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.errors import BAD_REQUEST, AppError
from app.models import KB, Document
from app.schemas import KBIn, KBOut

router = APIRouter(prefix="/kb", tags=["kb"])


@router.post("", response_model=KBOut, status_code=201)
def create_kb(payload: KBIn, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        payload.validated()
    except ValueError as exc:
        raise AppError(BAD_REQUEST, str(exc)) from exc
    kb = KB(
        name=payload.name,
        description=payload.description,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )
    db.add(kb)
    db.commit()
    db.refresh(kb)
    return KBOut.model_validate({**kb.__dict__, "doc_count": 0})


@router.get("", response_model=list[KBOut])
def list_kb(_: str = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(KB, func.count(Document.id).label("doc_count"))
        .outerjoin(Document, Document.kb_id == KB.id)
        .group_by(KB.id)
    ).all()
    return [KBOut.model_validate({**kb.__dict__, "doc_count": int(count)}) for kb, count in rows]


@router.delete("/{kb_id}", status_code=204)
def delete_kb(kb_id: int, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    kb = db.query(KB).get(kb_id)
    if kb is None:
        raise AppError(BAD_REQUEST, "知识库不存在")
    db.query(Document).filter_by(kb_id=kb_id).delete()
    db.delete(kb)
    db.commit()
    return Response(status_code=204)
