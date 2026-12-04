"""跑基线/优化两次 100 条评测，输出真实分数（供看板对比与 README 截图）。

用法：py -3.12 scripts/run_baseline.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{ROOT}/.pytest-tmp/seed.db")
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from scripts.seed_demo import ensure_user, seed  # noqa: E402


def main() -> None:
    # 内存向量库为进程内实现：seed 与评测共用同一个 TestClient 上下文
    db_file = ROOT / ".pytest-tmp/seed.db"
    if db_file.exists():
        db_file.unlink()
    with TestClient(app) as client:
        headers = ensure_user(client)
        result = seed(client, headers)
        ds = result["datasets"][0]
        kbs = client.get("/api/v1/kb", headers=headers).json()
        print(f"知识库: {[(kb['name'], kb['doc_count']) for kb in kbs]}")

        opt_kb = next(kb["id"] for kb in kbs if kb["name"] == "产品手册-优化切分")
        for label, kb_id, top_k in (
            ("基线(chunk=500,top_k=4)", kbs[0]["id"], 4),
            ("优化(chunk=80,top_k=6)", opt_kb, 6),
        ):
            resp = client.post(
                "/api/v1/eval/runs",
                json={"kb_id": kb_id, "dataset_id": ds, "config": {"top_k": top_k}},
                headers=headers,
            )
            run_id = resp.json()["run_id"]
            detail = client.get(f"/api/v1/eval/runs/{run_id}", headers=headers).json()
            print(f"{label} run #{run_id}: status={detail['status']} metrics={detail['metrics']}")


if __name__ == "__main__":
    main()
