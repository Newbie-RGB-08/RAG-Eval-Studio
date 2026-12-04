"""评测集与评测运行接口（PRD API #8–#14）。"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Request, UploadFile
from sqlalchemy import case as sa_case
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user
from app.core.errors import BAD_REQUEST, INVALID_CSV, NOT_FOUND, AppError
from app.models import EvalCase, EvalDataset, EvalResult, EvalRun
from app.schemas import CaseOut, CasesIn, DatasetIn, DatasetOut, RunIn, RunOut
from app.services.container import Services
from app.services.eval_import import parse_csv
from app.services.evaluator import run_eval

router = APIRouter(prefix="/eval", tags=["eval"])
settings = get_settings()

# 最差用例排序：NULL 分数排在最后。不能用 .nullslast()，它会生成 MySQL 8.0 不支持的
# "NULLS LAST" 语法（SQLite 下侥幸可用）。用 case 表达式实现跨 MySQL/PG/SQLite 一致语义。
WORST_CASES_ORDER = (
    sa_case((EvalResult.score.is_(None), 1), else_=0).asc(),
    EvalResult.score.asc(),
    EvalResult.id.asc(),
)


def _services(request: Request) -> Services:
    return request.app.state.services


@router.post("/datasets", response_model=DatasetOut, status_code=201)
def create_dataset(payload: DatasetIn, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = EvalDataset(name=payload.name, source=payload.source)
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return ds


@router.get("/datasets", response_model=list[DatasetOut])
def list_datasets(_: str = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(EvalDataset).all()


@router.post("/datasets/{dataset_id}/cases")
def add_cases(
    dataset_id: int,
    payload: CasesIn,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if db.query(EvalDataset).get(dataset_id) is None:
        raise AppError(NOT_FOUND, "数据集不存在")
    for case in payload.cases:
        db.add(
            EvalCase(
                dataset_id=dataset_id,
                question=case.question,
                reference_answer=case.reference_answer,
                reference_doc_ids=case.reference_doc_ids,
            )
        )
    db.commit()
    return {"imported": len(payload.cases), "failed": 0}


@router.post("/datasets/{dataset_id}/cases/import")
async def import_cases(
    dataset_id: int,
    file: UploadFile = File(...),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if db.query(EvalDataset).get(dataset_id) is None:
        raise AppError(NOT_FOUND, "数据集不存在")
    data = await file.read()
    try:
        rows, failed_rows = parse_csv(data)
    except ValueError as exc:
        raise AppError(INVALID_CSV, str(exc)) from exc
    for row in rows:
        db.add(EvalCase(dataset_id=dataset_id, **row))
    db.commit()
    return {"imported": len(rows), "failed_rows": failed_rows}


@router.get("/datasets/{dataset_id}/cases")
def list_cases(
    dataset_id: int,
    page: int = 1,
    size: int = 20,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if page < 1 or size < 1 or size > 200:
        raise AppError(BAD_REQUEST, "分页参数错误")
    total = db.query(EvalCase).filter_by(dataset_id=dataset_id).count()
    items = (
        db.query(EvalCase)
        .filter_by(dataset_id=dataset_id)
        .order_by(EvalCase.id)
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )
    return {
        "items": [CaseOut.model_validate(c).model_dump() for c in items],
        "total": total,
    }


@router.delete("/cases/{case_id}", status_code=204)
def delete_case(case_id: int, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    case = db.query(EvalCase).get(case_id)
    if case is None:
        raise AppError(NOT_FOUND, "用例不存在")
    db.delete(case)
    db.commit()


@router.post("/runs", response_model=RunOut, status_code=201)
def create_run(
    payload: RunIn,
    request: Request,
    bg: BackgroundTasks,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if db.query(EvalDataset).get(payload.dataset_id) is None:
        raise AppError(NOT_FOUND, "数据集不存在")
    strategy = {
        "top_k": int(payload.config.get("top_k", settings.TOP_K_DEFAULT)),
        "chunk_size": payload.config.get("chunk_size"),
        "model": getattr(_services(request).llm, "model", ""),
        "judge_model": getattr(_services(request).judge, "model", ""),
        "embedding_model": settings.EMBEDDING_MODEL,
    }
    run = EvalRun(
        kb_id=payload.kb_id,
        dataset_id=payload.dataset_id,
        strategy_json=strategy,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if settings.is_test:
        # 测试环境同步执行，便于确定性断言（执行的是同一个 run_eval 函数）
        with SessionLocal() as task_db:
            run_eval(int(run.id), task_db, _services(request))
    else:
        bg.add_task(_run_task, int(run.id), _services(request))
    return RunOut(run_id=int(run.id))


def _run_task(run_id: int, services: Services) -> None:
    with SessionLocal() as db:
        run_eval(run_id, db, services)


@router.get("/runs/{run_id}")
def get_run(run_id: int, _: str = Depends(get_current_user), db: Session = Depends(get_db)):
    run = db.query(EvalRun).get(run_id)
    if run is None:
        raise AppError(NOT_FOUND, "评测任务不存在")
    results = db.query(EvalResult).filter_by(run_id=run_id).order_by(*WORST_CASES_ORDER).limit(10).all()
    return {
        "run_id": run.id,
        "status": run.status,
        "metrics": run.metrics_json,
        "strategy": run.strategy_json,
        "worst_cases": [
            {
                "question": r.question,
                "answer": r.answer,
                "score": r.score,
                "judge_reason": r.judge_reason,
            }
            for r in results
        ],
    }


@router.get("/runs")
def list_runs(_: str = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = db.query(EvalRun).order_by(EvalRun.id.desc()).all()
    return [
        {
            "id": r.id,
            "status": r.status,
            "metrics": r.metrics_json,
            "strategy": r.strategy_json,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in runs
    ]
