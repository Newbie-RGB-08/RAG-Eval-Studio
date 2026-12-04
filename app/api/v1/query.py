"""问答 SSE 接口（PRD API #6）与召回调试接口（#7）。"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.errors import KB_NOT_READY, AppError
from app.schemas import DebugIn, HitOut, QueryIn
from app.services.container import Services
from app.services.generator import sse_events
from app.services.retriever import retrieve

router = APIRouter(tags=["query"])


def _services(request: Request) -> Services:
    return request.app.state.services


@router.post("/query")
async def query(
    payload: QueryIn,
    request: Request,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    services = _services(request)
    hits = retrieve(
        payload.question,
        payload.kb_id,
        payload.top_k,
        db=db,
        services=services,
    )
    if not hits:
        raise AppError(KB_NOT_READY, "知识库中没有可检索的资料")
    return StreamingResponse(
        sse_events(payload.question, hits, services),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/retrieve/debug", response_model=list[HitOut])
def debug_retrieve(
    payload: DebugIn,
    request: Request,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    hits = retrieve(
        payload.question,
        payload.kb_id,
        payload.top_k,
        db=db,
        services=_services(request),
    )
    return [
        HitOut(
            chunk_id=h.chunk_id,
            content=h.content,
            source=h.source,
            page_no=h.page_no,
            score=h.score,
        )
        for h in hits
    ]
