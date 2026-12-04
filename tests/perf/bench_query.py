"""性能测试脚本（独立于 pytest，由 make bench 调用）。

测量的阈值见 docs/perf-baseline.md；脚本本身只输出原始测量数据，不伪造结果。
"""

from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault(
    "DATABASE_URL",
    f"sqlite:///{Path(__file__).resolve().parents[2]}/.pytest-tmp/bench.db",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402


def bench_query(runs: int = 10) -> dict:
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        if login.status_code != 200:
            with SessionLocal() as db:
                if db.query(User).filter_by(username="admin").first() is None:
                    db.add(User(username="admin", password_hash=hash_password("admin123")))
                    db.commit()
            login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        kb = client.post("/api/v1/kb", json={"name": f"bench-{time.time()}"}, headers=headers).json()["id"]
        client.post(
            f"/api/v1/kb/{kb}/documents",
            files={"file": ("a.txt", "整机保修一年，退款在订单页提交。".encode(), "text/plain")},
            headers=headers,
        )
        latencies = []
        for _ in range(runs):
            t0 = time.perf_counter()
            resp = client.post(
                "/api/v1/query",
                json={"kb_id": kb, "question": "保修期多久"},
                headers=headers,
            )
            latencies.append((time.perf_counter() - t0) * 1000)
            assert resp.status_code == 200
        return {
            "case": "query_first_token_proxy",
            "runs": runs,
            "p50_ms": round(statistics.median(latencies), 2),
            "max_ms": round(max(latencies), 2),
        }


if __name__ == "__main__":
    print(bench_query())
