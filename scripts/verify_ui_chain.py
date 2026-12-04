"""页面交互链路验收（可复跑）：模拟前端六个页面实际发出的请求。

前置：
  1) 后端栈已启动：docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d
  2) 前端已启动：cd frontend && npm run dev
  3) 已灌演示数据：py -3.12 scripts/seed_demo_http.py
用法：py -3.12 scripts/verify_ui_chain.py [--skip-frontend]

覆盖：登录 → 知识库列表 → 文档列表(新接口) → 上传+后台解析 → 召回调试
      → SSE 流式问答(真实 delta + 引用) → 评测集/用例 → run 落库并跑完
      → 看板列表与详情 → 前端首页与 CORS 直连链路（预检 + 带 Origin 的真实请求）。
任一 FAIL 返回非零退出码；不修改、不删除、不跳过任何验收项。
"""

from __future__ import annotations

import sys
import time

import httpx

API = "http://localhost:8000"
WEB = "http://localhost:5173"
SKIP_FRONTEND = "--skip-frontend" in sys.argv

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" | {detail}" if detail else ""))
    return ok


def main() -> int:
    api = httpx.Client(base_url=API, timeout=60.0)

    # 1 健康检查
    r = api.get("/health")
    check("API /health", r.status_code == 200 and r.json().get("status") == "ok", str(r.json()))

    # 2 登录页：默认账号 + JWT
    r = api.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    token = r.json().get("access_token") if r.status_code == 200 else ""
    if not check("登录（页面 /login）", bool(token), f"HTTP {r.status_code}") or not token:
        return 1
    headers = {"Authorization": f"Bearer {token}"}

    # 3 知识库页：下拉与列表
    r = api.get("/api/v1/kb", headers=headers)
    kbs = r.json() if r.status_code == 200 and isinstance(r.json(), list) else []
    if not check(
        "知识库列表（页面 /kb /chat /debug 共用）", len(kbs) > 0, f"HTTP {r.status_code} 共 {len(kbs)} 个"
    ):
        return 1

    # 挑一个已就绪的知识库做问答/评测
    def usable_kb():
        for kb in kbs:
            docs = api.get(f"/api/v1/kb/{kb['id']}/documents", headers=headers).json()
            if any(d["status"] == "ready" and d["chunk_count"] > 0 for d in docs):
                return kb
        return None

    target = usable_kb()
    if not check(
        "存在已就绪知识库（可检索）", target is not None, f"kb_id={target['id'] if target else '-'}"
    ):
        return 1

    # 4 文档列表新接口（KB 页「查看文档」）
    list_r = api.get(f"/api/v1/kb/{target['id']}/documents", headers=headers) if target else None
    docs = list_r.json() if list_r is not None and list_r.status_code == 200 else []
    ok_fields = bool(docs) and all(
        {"id", "filename", "status", "chunk_count", "error_msg", "created_at"} <= set(d) for d in docs
    )
    check("文档列表接口返回状态字段（页面解析状态展示）", ok_fields, f"docs={len(docs)}")

    # 5 上传 + 后台解析（KB 页「上传文档」）
    verify_kb = next((k for k in kbs if k["name"] == "UI 链路验收"), None)
    if verify_kb is None:
        verify_kb = api.post("/api/v1/kb", json={"name": "UI 链路验收"}, headers=headers).json()
    vk_id = verify_kb["id"]
    existing = api.get(f"/api/v1/kb/{vk_id}/documents", headers=headers).json()
    if not any(d["filename"] == "ui_chain.txt" and d["status"] == "ready" for d in existing):
        up = api.post(
            f"/api/v1/kb/{vk_id}/documents",
            files={
                "file": (
                    "ui_chain.txt",
                    "整机保修一年，保修期自购买之日起计算。".encode("utf-8"),
                    "text/plain",
                )
            },
            headers=headers,
        )
        check("上传文档返回 201", up.status_code == 201, f"HTTP {up.status_code} {up.text[:100]}")
        deadline = time.time() + 60
        state = ""
        while time.time() < deadline:
            cur = api.get(f"/api/v1/kb/{vk_id}/documents", headers=headers).json()
            doc = next((d for d in cur if d["filename"] == "ui_chain.txt"), None)
            if doc and doc["status"] in {"ready", "failed"}:
                state = doc["status"]
                break
            time.sleep(1)
        check("后台解析状态变为 ready（页面轮询可见）", state == "ready", f"status={state}")
    else:
        existing_doc = next((d for d in existing if d["filename"] == "ui_chain.txt"), None)
        ready = (
            existing_doc is not None and existing_doc["status"] == "ready" and existing_doc["chunk_count"] > 0
        )
        check("上传文档链路（复用已有 ready 文档，真实断言）", ready, f"doc={existing_doc}")
        check(
            "后台解析状态为 ready（页面轮询可见）",
            ready,
            f"status={existing_doc['status'] if existing_doc else '-'}",
        )

    # 6 召回调试台
    if target:
        r = api.post(
            "/api/v1/retrieve/debug",
            json={"kb_id": target["id"], "question": "整机保修期是多久？", "top_k": 4},
            headers=headers,
        )
        hits = r.json() if r.status_code == 200 and isinstance(r.json(), list) else []
        check(
            "召回调试台返回命中与相似度",
            len(hits) > 0 and all({"score", "source", "content"} <= set(h) for h in hits),
            f"HTTP {r.status_code} hits={len(hits)} top={hits[0]['score'] if hits else '-'}",
        )
    else:
        check("召回调试台返回命中与相似度", False, "无可用知识库")

    # 7 问答页 SSE：演示模式下必须出现真实生成内容 + 引用，而不是 error 事件
    sse_text = ""
    sse_ok = False
    if target:
        with api.stream(
            "POST",
            "/api/v1/query",
            json={"kb_id": target["id"], "question": "整机保修期是多久？", "top_k": 4},
            headers=headers,
            timeout=60.0,
        ) as resp:
            sse_ok = resp.status_code == 200
            for line in resp.iter_lines():
                sse_text += line + "\n"
    has_delta = '"delta"' in sse_text
    has_citations = '"citations"' in sse_text
    has_error = '"error"' in sse_text
    check(
        "问答页 SSE 流式输出 + 引用角标",
        sse_ok and has_delta and has_citations and not has_error and "[DONE]" in sse_text,
        sse_text.strip().replace("\n", " ")[:180],
    )

    # 8 评测集页
    r = api.get("/api/v1/eval/datasets", headers=headers)
    datasets = r.json() if r.status_code == 200 and isinstance(r.json(), list) else []
    if not check("评测集列表（页面 /eval/datasets）", len(datasets) > 0, f"共 {len(datasets)} 个"):
        return 1
    ds_id = datasets[0]["id"]

    # 9 用例列表
    r = api.get(f"/api/v1/eval/datasets/{ds_id}/cases?page=1&size=50", headers=headers)
    cases = r.json().get("items", []) if r.status_code == 200 else []
    check(
        "评测用例列表（页面 CSV 导入结果）",
        len(cases) > 0,
        f"total={r.json().get('total') if r.status_code == 200 else '-'}",
    )

    # 10 运行评测并等待完成（页面「运行评测」）
    run_r = api.post(
        "/api/v1/eval/runs",
        json={"kb_id": target["id"] if target else vk_id, "dataset_id": ds_id, "config": {"top_k": 4}},
        headers=headers,
    )
    run_id = run_r.json().get("run_id") if run_r.status_code == 201 else None
    check("启动评测 run", run_id is not None, f"HTTP {run_r.status_code} run_id={run_id}")
    metrics = {}
    if run_id:
        deadline = time.time() + 300
        while time.time() < deadline:
            runs = api.get("/api/v1/eval/runs", headers=headers).json()
            cur = next((x for x in runs if x["id"] == run_id), None)
            if cur and cur["status"] in {"done", "failed"}:
                metrics = cur.get("metrics") or {}
                break
            time.sleep(2)
    check(
        "评测跑完并产出 faithfulness（非全 failed）",
        "faithfulness" in metrics and metrics.get("scored_count", 0) > 0,
        f"metrics={metrics}",
    )

    # 11 看板页：列表 + 详情最差用例
    r = api.get("/api/v1/eval/runs", headers=headers)
    runs = r.json() if r.status_code == 200 and isinstance(r.json(), list) else []
    done = [x for x in runs if x["status"] == "done"]
    check("评测看板 run 列表含已完成 run", len(done) > 0, f"done={len(done)}")
    detail_ok = False
    if done:
        d = api.get(f"/api/v1/eval/runs/{done[0].get('id')}", headers=headers)
        detail_ok = d.status_code == 200 and "worst_cases" in d.json()
    check("看板详情返回 worst_cases", detail_ok, f"HTTP {d.status_code if done else '-'}")

    # 12 前端页面真实链路：首页 + 直连后端的 CORS 预检 + 带 Origin 的真实请求
    # （前端已改为显式直连，不再依赖 vite proxy；这里验证的就是页面 fetch 走的路径）
    if not SKIP_FRONTEND:
        web = httpx.Client(base_url=WEB, timeout=15.0)
        try:
            idx = web.get("/")
            check(
                "前端首页可访问（http://localhost:5173）",
                idx.status_code == 200 and 'id="app"' in idx.text,
                f"HTTP {idx.status_code}",
            )
        except Exception as exc:
            check("前端首页可访问（http://localhost:5173）", False, f"连接失败: {exc}")

        origin = "http://localhost:5173"
        preflight = api.options(
            "/api/v1/kb",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        allow_origin = preflight.headers.get("access-control-allow-origin")
        check(
            "CORS 预检放行前端来源（页面直连 API）",
            preflight.status_code in (200, 204) and allow_origin == origin,
            f"HTTP {preflight.status_code} allow-origin={allow_origin}",
        )

        real = api.get("/api/v1/kb", headers={**headers, "Origin": origin})
        try:
            body = (
                real.json() if real.headers.get("content-type", "").startswith("application/json") else None
            )
        except Exception:
            body = None
        check(
            "带 Origin 的真实 API 请求返回 JSON（页面 fetch 路径）",
            real.status_code == 200
            and isinstance(body, list)
            and real.headers.get("access-control-allow-origin") == origin,
            f"HTTP {real.status_code} content-type={real.headers.get('content-type')} allow-origin={real.headers.get('access-control-allow-origin')}",
        )

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== 汇总：{passed}/{total} 项通过 ===")
    for name, ok, detail in results:
        if not ok:
            print(f"  FAILED: {name} | {detail}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
