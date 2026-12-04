"""T4-D2/D3/R1：Judge 可复现性、校准记录、run 中断恢复。"""

from datetime import datetime, timedelta

from app.core.database import SessionLocal
from app.models import EvalRun
from app.tasks.recovery import recover_interrupted_work


def test_judge_reproducibility(client, auth_headers, unique_name):
    """T4-D2：同参数两次 run 分数波动 ≤ 0.02。"""
    kb_id = client.post("/api/v1/kb", json={"name": unique_name + "kb"}, headers=auth_headers).json()["id"]
    client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("a.txt", "保修一年。退款在订单页。".encode("utf-8"), "text/plain")},
        headers=auth_headers,
    )
    ds_id = client.post("/api/v1/eval/datasets", json={"name": unique_name}, headers=auth_headers).json()[
        "id"
    ]
    client.post(
        f"/api/v1/eval/datasets/{ds_id}/cases",
        json={"cases": [{"question": "保修期", "reference_answer": "一年"}]},
        headers=auth_headers,
    )
    scores = []
    for _ in range(2):
        run_id = client.post(
            "/api/v1/eval/runs",
            json={"kb_id": kb_id, "dataset_id": ds_id, "config": {"top_k": 4}},
            headers=auth_headers,
        ).json()["run_id"]
        scores.append(
            client.get(f"/api/v1/eval/runs/{run_id}", headers=auth_headers).json()["metrics"]["faithfulness"]
        )
    assert abs(scores[0] - scores[1]) <= 0.02, scores


def test_run_recovery():
    """T4-R1：超时 running run 被置 failed，不留下僵尸。"""
    with SessionLocal() as db:
        run = EvalRun(kb_id=1, dataset_id=1, status="running", strategy_json={})
        db.add(run)
        db.commit()
        run_id = run.id
        # 人为把 updated_at 调到 10 分钟前
        db.query(EvalRun).filter_by(id=run_id).update({"updated_at": datetime.now() - timedelta(minutes=10)})
        db.commit()
    with SessionLocal() as db:
        result = recover_interrupted_work(db)
        assert result["runs"] >= 1
        assert db.query(EvalRun).get(run_id).status == "failed"
