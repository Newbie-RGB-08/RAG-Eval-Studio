"""生产容器链路验证（可复跑）。

前置：docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d
验证内容：health → 登录 → 建库 → 上传 → 后台解析 → MySQL/pgvector/S3 三处真实落盘
         → 真实向量检索 → SSE 问答容错 → 评测 run 落库。
不修改任何业务数据之外的状态；每项独立断言，失败即返回非零退出码。
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:8000"
COMPOSE = [
    "docker",
    "compose",
    "-f",
    "docker-compose.yml",
    "-f",
    "docker-compose.s3lite.yml",
]

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" | {detail}" if detail else ""))
    return ok


def compose_exec(service: str, cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(
        [*COMPOSE, "exec", "-T", service, *cmd],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return p.returncode, (p.stdout + p.stderr).strip()


def sql_int(service: str, cmd: list[str]) -> int:
    rc, out = compose_exec(service, cmd)
    if rc != 0:
        return -1
    nums = [int(x) for x in out.split() if x.lstrip("-").isdigit()]
    return nums[-1] if nums else -1


def main() -> int:
    client = httpx.Client(base_url=BASE, timeout=30.0)

    # 1. 健康检查
    r = client.get("/health")
    check("API /health", r.status_code == 200 and r.json().get("status") == "ok", str(r.json()))

    # 2. 登录（MySQL user 表 + JWT）
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    token = r.json().get("access_token") if r.status_code == 200 else ""
    check("登录（MySQL 真实账号）", bool(token), f"HTTP {r.status_code}")
    if not token:
        return 1
    headers = {"Authorization": f"Bearer {token}"}

    # 3. 建知识库
    r = client.post("/api/v1/kb", json={"name": "容器链路验证"}, headers=headers)
    kb_id = r.json().get("id") if r.status_code == 201 else None
    check("创建知识库", kb_id is not None, f"HTTP {r.status_code} kb_id={kb_id}")
    if kb_id is None:
        return 1

    # 4. 上传文档（对象存储真实写入 + document 落库）
    content = "整机保修期为一年，保修期自购买之日起计算。客服工作时间为 9:00 至 18:00。\n退款需在订单页提交申请，7 个工作日内处理。"
    r = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("容器验证.txt", content.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    doc_id = r.json().get("document_id") if r.status_code == 201 else None
    check("上传文档（HTTP 201）", doc_id is not None, f"HTTP {r.status_code} {r.text[:120]}")
    if doc_id is None:
        return 1

    # 5. 等待 BackgroundTasks 解析完成（生产路径不加 --reload）
    status, chunk_count = "", 0
    for _ in range(30):
        r = client.get(f"/api/v1/documents/{doc_id}", headers=headers)
        if r.status_code == 200:
            status = r.json().get("status", "")
            chunk_count = r.json().get("chunk_count") or 0
            if status in {"ready", "failed"}:
                break
        time.sleep(1)
    check(
        "后台解析入库完成（status=ready）",
        status == "ready" and chunk_count > 0,
        f"status={status} chunk_count={chunk_count}",
    )

    # 6. MySQL 真实落库直查
    meta_rows = sql_int(
        "mysql",
        [
            "mysql",
            "-uroot",
            "-proot",
            "aiqa",
            "-N",
            "-B",
            "-e",
            f"SELECT COUNT(*) FROM chunk_meta WHERE kb_id={kb_id}",
        ],
    )
    check("MySQL chunk_meta 真实写入", meta_rows > 0, f"rows={meta_rows}")

    # 7. 对象存储真实落盘直查（s3rver 目录即 bucket）
    rc, out = compose_exec("minio", ["ls", f"/data/rag-docs/kb_{kb_id}"])
    check("对象存储真实落盘", rc == 0 and bool(out.strip()), out[:120])

    # 8. pgvector 真实写入 + kb_id 列（验证跨库 JOIN 修复）
    vec_rows = sql_int(
        "postgres",
        [
            "psql",
            "-U",
            "postgres",
            "-d",
            "vectordb",
            "-t",
            "-A",
            "-c",
            f"SELECT COUNT(*) FROM chunk_embedding WHERE kb_id={kb_id}",
        ],
    )
    check("pgvector chunk_embedding 真实写入", vec_rows > 0, f"rows={vec_rows}")

    # 9. 真实向量检索（pgvector 余弦/HNSW 路径）
    r = client.post(
        "/api/v1/retrieve/debug",
        json={"question": "整机保修期是多久？", "kb_id": kb_id, "top_k": 3},
        headers=headers,
    )
    hits = r.json() if r.status_code == 200 and isinstance(r.json(), list) else []
    check(
        "真实 pgvector 检索返回命中",
        len(hits) > 0 and all("score" in h for h in hits),
        f"HTTP {r.status_code} hits={len(hits)} top_score={hits[0]['score'] if hits else '-'}",
    )

    # 10. SSE 问答：无 LLM key 时须返回 error 事件 + [DONE]，HTTP 不断开
    sse_text = ""
    with client.stream(
        "POST",
        "/api/v1/query",
        json={"question": "整机保修期是多久？", "kb_id": kb_id, "top_k": 3},
        headers=headers,
        timeout=30.0,
    ) as resp:
        sse_ok = resp.status_code == 200
        for line in resp.iter_lines():
            sse_text += line + "\n"
    has_done = "[DONE]" in sse_text
    has_event = any(k in sse_text for k in ("error", "citations", "delta"))
    check("SSE 问答流完整（含事件 + [DONE]）", sse_ok and has_done and has_event, sse_text.strip()[:160])

    # 11. 评测 run 落库（验证 eval 表链路，不伪造分数）
    r = client.post(
        "/api/v1/eval/datasets",
        json={"name": "容器验证集", "source": "manual"},
        headers=headers,
    )
    ds_id = r.json().get("id") if r.status_code == 201 else None
    run_id = None
    if ds_id:
        rc = client.post(
            f"/api/v1/eval/datasets/{ds_id}/cases",
            json={"cases": [{"question": "整机保修期是多久？", "reference_answer": "一年"}]},
            headers=headers,
        )
        check("评测用例导入", rc.status_code == 200, f"HTTP {rc.status_code} {rc.text[:100]}")
        rr = client.post(
            "/api/v1/eval/runs",
            json={"dataset_id": ds_id, "kb_id": kb_id, "config": {"top_k": 3}},
            headers=headers,
        )
        run_id = rr.json().get("run_id") if rr.status_code == 201 else None
    run_rows = sql_int(
        "mysql",
        ["mysql", "-uroot", "-proot", "aiqa", "-N", "-B", "-e", "SELECT COUNT(*) FROM eval_run"],
    )
    check("评测 run 真实落库", run_id is not None and run_rows > 0, f"run_id={run_id} rows={run_rows}")

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== 汇总：{passed}/{total} 项通过 ===")
    for name, ok, detail in results:
        if not ok:
            print(f"  FAILED: {name} | {detail}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
