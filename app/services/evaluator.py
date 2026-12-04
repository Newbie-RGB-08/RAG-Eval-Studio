"""评测运行：逐条问答 → Judge 忠实度 → 落库 → 汇总（PRD 模块 7）。"""

from __future__ import annotations

import json
import re
import statistics
import time

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import JUDGE_PARSE_ERROR, AppError
from app.core.observability import record_span, start_trace
from app.models import EvalCase, EvalResult, EvalRun
from app.services.container import Services
from app.services.generator import generate_nonstream
from app.services.retriever import retrieve

settings = get_settings()

JUDGE_PROMPT = """判断答案是否完全由给定资料支持。只输出 JSON：{{"score": 0或1, "reason": "一句理由"}}。
资料：{context}
答案：{answer}
"""


def parse_judge_output(raw: str) -> dict:
    """容错解析：markdown 代码块、多余文字、截断 JSON。失败抛 JUDGE_PARSE_ERROR。"""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    m = re.search(r"\{[^{}]*\}", text, re.S)
    if not m:
        raise AppError(JUDGE_PARSE_ERROR, "裁判输出中没有 JSON")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        # 截断修复：补齐缺失的引号/括号后再试一次
        fixed = m.group(0)
        if not fixed.endswith("}"):
            fixed += '"}' if fixed.count('"') % 2 else "}"
        try:
            data = json.loads(fixed)
        except json.JSONDecodeError as exc:
            raise AppError(JUDGE_PARSE_ERROR, "裁判 JSON 解析失败") from exc
    score = data.get("score")
    if score not in (0, 1, 0.0, 1.0):
        raise AppError(JUDGE_PARSE_ERROR, "裁判 score 不是 0/1")
    return {"score": int(score), "reason": str(data.get("reason", ""))[:500]}


def judge_answer(answer: str, context: str, services: Services, trace_id: str) -> dict:
    prompt = JUDGE_PROMPT.format(context=context, answer=answer)
    last_exc: Exception | None = None
    for _ in range(2):
        try:
            out = services.judge.invoke(prompt, max_tokens=256)
            parsed = parse_judge_output(out.content)
            record_span(trace_id, "judge", score=parsed["score"], reason=parsed["reason"], model=out.model)
            return parsed
        except AppError as exc:
            last_exc = exc
    raise last_exc or AppError(JUDGE_PARSE_ERROR)


def run_eval(run_id: int, db: Session, services: Services) -> dict:
    run = db.query(EvalRun).get(run_id)
    if run is None:
        raise AppError(404, "评测任务不存在")
    run.status = "running"
    db.commit()
    strategy = run.strategy_json or {}
    top_k = int(strategy.get("top_k", settings.TOP_K_DEFAULT))
    cases = db.query(EvalCase).filter_by(dataset_id=run.dataset_id).all()
    trace_id = start_trace("eval_run", run_id=run_id, case_count=len(cases), strategy=strategy)
    scores: list[int] = []
    latencies: list[int] = []
    failed = 0

    for case in cases:
        case_trace = start_trace("eval_case", run_id=run_id, case_id=case.id)
        t0 = time.perf_counter()
        try:
            hits = retrieve(case.question, run.kb_id, top_k, db=db, services=services, trace_id=case_trace)
            answer = generate_nonstream(case.question, hits, services, case_trace)
            context = "\n".join(h.content for h in hits)
            judged = judge_answer(answer, context, services, case_trace)
            score: float | None = judged["score"]
            reason = judged["reason"]
        except Exception as exc:
            score = None
            reason = str(exc)[:500]
            failed += 1
        latency = int((time.perf_counter() - t0) * 1000)
        latencies.append(latency)
        if score is not None:
            scores.append(int(score))
        db.add(
            EvalResult(
                run_id=run_id,
                case_id=case.id,
                question=case.question,
                answer=locals().get("answer", ""),
                retrieved_chunk_ids=",".join(str(h.chunk_id) for h in locals().get("hits", [])),
                score=score,
                judge_reason=reason,
                latency_ms=latency,
            )
        )
        db.commit()

    metrics = {
        "faithfulness": statistics.mean(scores) if scores else 0.0,
        "count": len(cases),
        "scored_count": len(scores),
        "failed_count": failed,
        "avg_latency_ms": int(statistics.mean(latencies)) if latencies else 0,
    }
    run.status = "done"
    run.metrics_json = metrics
    from datetime import datetime

    run.finished_at = datetime.now()
    db.commit()
    record_span(trace_id, "eval_run.result", **metrics)
    return metrics
