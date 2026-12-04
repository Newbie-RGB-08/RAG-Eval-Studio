"""一键灌入演示数据（3 个知识库 + 100 条黄金集）。

用法：py -3.12 scripts/seed_demo.py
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
from scripts.gen_golden_set import generate  # noqa: E402


def ensure_user(client) -> dict:
    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    if login.status_code != 200:
        from app.core.database import SessionLocal
        from app.core.security import hash_password
        from app.models import User

        with SessionLocal() as db:
            if not db.query(User).filter_by(username="admin").first():
                db.add(User(username="admin", password_hash=hash_password("admin123")))
                db.commit()
        login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def seed(client, headers: dict) -> dict:
    """在同一应用上下文内灌入数据，向量保留在内存向量库中。"""
    generate(ROOT / "tests/data/golden_set.csv")
    docs = {
        "产品手册": "整机保修一年。保修期自购买之日起计算。产品分为安装、使用与维护三个章节。",
        "售后 FAQ": "退款需在订单页提交申请，7 个工作日内处理。客服工作时间为 9:00 至 18:00。",
        "规章制度": "年假按司龄计算，每满一年增加一天。试用期不享受年假。",
    }
    for name, content in docs.items():
        kb = client.post("/api/v1/kb", json={"name": name}, headers=headers).json()["id"]
        client.post(
            f"/api/v1/kb/{kb}/documents",
            files={"file": (f"{name}.txt", content.encode("utf-8"), "text/plain")},
            headers=headers,
        )
    # 参数对比用：同资料、更小切分（真实实验组）
    opt = client.post(
        "/api/v1/kb",
        json={"name": "产品手册-优化切分", "chunk_size": 80, "chunk_overlap": 10},
        headers=headers,
    ).json()["id"]
    client.post(
        f"/api/v1/kb/{opt}/documents",
        files={"file": ("产品手册.txt", docs["产品手册"].encode("utf-8"), "text/plain")},
        headers=headers,
    )
    ds = client.post("/api/v1/eval/datasets", json={"name": "黄金集 100"}, headers=headers).json()["id"]
    csv_data = (ROOT / "tests/data/golden_set.csv").read_bytes()
    result = client.post(
        f"/api/v1/eval/datasets/{ds}/cases/import",
        files={"file": ("golden_set.csv", csv_data, "text/csv")},
        headers=headers,
    ).json()
    return {"datasets": [ds], "imported": result["imported"]}


def main() -> None:
    with TestClient(app) as client:
        result = seed(client, ensure_user(client))
    print(f"演示数据完成：3 个知识库，黄金集导入 {result['imported']} 条")


if __name__ == "__main__":
    main()
