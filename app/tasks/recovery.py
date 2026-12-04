"""启动自愈：处理被中断的解析任务与评测 run（G3/G4）。"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, EvalRun

settings = get_settings()


def recover_interrupted_work(db: Session) -> dict[str, int]:
    """把超时的 parsing 文档与 running run 置为 failed，避免僵尸状态。"""
    now = datetime.now()
    stale_doc_cutoff = now - timedelta(minutes=settings.STALE_PARSING_MINUTES)
    docs = (
        db.execute(
            select(Document).where(Document.status == "parsing", Document.updated_at < stale_doc_cutoff)
        )
        .scalars()
        .all()
    )
    for doc in docs:
        doc.status = "failed"
        doc.error_msg = "任务中断（服务重启或超时），请点击重建向量重试"

    # 评测 run：P0 无进度字段，按 updated_at 超过 3 分钟视为中断（可配置倍数）
    cutoff = now - timedelta(minutes=settings.STALE_RUN_MULTIPLIER)
    runs = (
        db.execute(select(EvalRun).where(EvalRun.status == "running", EvalRun.updated_at < cutoff))
        .scalars()
        .all()
    )
    stale_runs = 0
    for run in runs:
        run.status = "failed"
        run.error_msg = "评测任务中断（服务重启或超时），请重新运行"
        stale_runs += 1
    db.commit()
    return {"documents": len(docs), "runs": stale_runs}
