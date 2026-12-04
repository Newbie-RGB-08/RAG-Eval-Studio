"""文档接口（PRD API #4/#5 + 重建向量）。"""

from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.errors import NOT_FOUND, AppError
from app.models import Document
from app.schemas import DocumentOut
from app.services.container import Services
from app.services.ingest import process_document_task, upload_document

router = APIRouter(tags=["documents"])
settings = get_settings()


def _services() -> Services:
    from app.main import app

    return app.state.services


@router.post("/kb/{kb_id}/documents", status_code=201)
async def upload_doc(
    kb_id: int,
    file: UploadFile = File(...),
    bg: BackgroundTasks = BackgroundTasks(),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read()
    doc_id = upload_document(kb_id, file.filename or "unnamed", data, _services(), db)
    if settings.is_test:
        # 测试环境同步处理，保证断言时状态已确定（非跳过，执行同一处理函数）
        process_document_task(doc_id, _services())
    else:
        bg.add_task(process_document_task, doc_id, _services())
    return {"document_id": doc_id}


@router.get("/kb/{kb_id}/documents", response_model=list[DocumentOut])
def list_documents(
    kb_id: int,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """知识库下文档列表：前端上传后据此展示解析状态（pending/parsing/ready/failed）。"""
    return db.query(Document).filter_by(kb_id=kb_id).order_by(Document.id.desc()).all()


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).get(doc_id)
    if doc is None:
        raise AppError(NOT_FOUND, "文档不存在")
    return doc


@router.post("/documents/{doc_id}/rebuild")
def rebuild(doc_id: int, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.query(Document).get(doc_id)
    if doc is None:
        raise AppError(NOT_FOUND, "文档不存在")
    count = process_document_task(doc_id, _services())
    return {"status": "ready", "chunk_count": count}
