"""检索（PRD 模块 4）：问题向量化 → Top-K → 关联 chunk_meta。"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.observability import record_span, start_trace, tracer
from app.models import ChunkMeta
from app.services.container import Services


@dataclass
class Hit:
    chunk_id: int
    content: str
    source: str | None
    page_no: int | None
    score: float


def retrieve(
    question: str,
    kb_id: int,
    top_k: int,
    *,
    db: Session,
    services: Services,
    trace_id: str | None = None,
) -> list[Hit]:
    trace_id = trace_id or start_trace("retrieve", kb_id=kb_id, question=question[:200])
    with tracer.span(trace_id, "retrieve", kb_id=kb_id, top_k=top_k) as span:
        qv = services.embedding.embed_query(question)
        scored = services.vectors.search(qv, kb_id, top_k)
        hits: list[Hit] = []
        for chunk_id, score in scored:
            meta = db.query(ChunkMeta).get(chunk_id)
            if meta is None or meta.kb_id != kb_id:
                continue  # 向量与元数据不一致时跳过，保证 kb 隔离
            hits.append(
                Hit(
                    chunk_id=int(meta.id),
                    content=meta.content,
                    source=meta.source,
                    page_no=meta.page_no,
                    score=float(score),
                )
            )
        span.data.update(
            {"chunk_ids": [h.chunk_id for h in hits], "scores": [round(h.score, 4) for h in hits]}
        )
        record_span(trace_id, "retrieve.result", count=len(hits))
        return hits
