"""一键灌入页面演示数据（通过 HTTP 调用正在运行的容器 API，非 TestClient）。

前置：
  1) docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d 已就绪
  2) .env 为离线演示模式：LLM_MODE=fake / JUDGE_MODE=fake / EMBEDDING_MODE=fake
用法：py -3.12 scripts/seed_demo_http.py

幂等设计：同名知识库 / 数据集复用，已就绪文档不重复上传；每次执行新增 2 个 run，
便于评测看板出现多根柱子做对比。不伪造任何分数，全部由真实 API + 真实 Judge 计算。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = "http://localhost:8000"
TIMEOUT = 60.0

DOCS = {
    "产品手册": "整机保修一年。保修期自购买之日起计算。产品分为安装、使用与维护三个章节。",
    "售后 FAQ": "退款需在订单页提交申请，7 个工作日内处理。客服工作时间为 9:00 至 18:00。",
    "规章制度": "年假按司龄计算，每满一年增加一天。试用期不享受年假。",
}


def wait_docs(client: httpx.Client, headers: dict, kb_id: int, expected: int, desc: str) -> None:
    """轮询新文档列表接口，等待后台解析完成（页面看到的状态同源）。"""
    deadline = time.time() + 90
    while time.time() < deadline:
        docs = client.get(f"/api/v1/kb/{kb_id}/documents", headers=headers).json()
        if len(docs) >= expected and all(d["status"] in {"ready", "failed"} for d in docs):
            bad = [d for d in docs if d["status"] != "ready"]
            if bad:
                print(f"  [WARN] {desc} 有解析失败文档: {[(d['filename'], d['error_msg']) for d in bad]}")
            return
        time.sleep(1)
    raise RuntimeError(f"{desc} 文档解析超时（90s）")


def ensure_kb(client: httpx.Client, headers: dict, name: str, **params) -> int:
    for kb in client.get("/api/v1/kb", headers=headers).json():
        if kb["name"] == name:
            return kb["id"]
    payload = {"name": name, **params}
    r = client.post("/api/v1/kb", json=payload, headers=headers)
    r.raise_for_status()
    return r.json()["id"]


def ensure_doc(client: httpx.Client, headers: dict, kb_id: int, filename: str, content: str) -> None:
    docs = client.get(f"/api/v1/kb/{kb_id}/documents", headers=headers).json()
    if any(d["filename"] == filename and d["status"] == "ready" for d in docs):
        return
    r = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": (filename, content.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    r.raise_for_status()
    wait_docs(client, headers, kb_id, len(docs) + 1, filename)


def ensure_dataset(client: httpx.Client, headers: dict, csv_path: Path) -> int:
    for ds in client.get("/api/v1/eval/datasets", headers=headers).json():
        if ds["name"] == "黄金集 100":
            ds_id = ds["id"]
            break
    else:
        r = client.post(
            "/api/v1/eval/datasets", json={"name": "黄金集 100", "source": "csv"}, headers=headers
        )
        r.raise_for_status()
        ds_id = r.json()["id"]

    total = client.get(f"/api/v1/eval/datasets/{ds_id}/cases?page=1&size=1", headers=headers).json()["total"]
    if total == 0:
        r = client.post(
            f"/api/v1/eval/datasets/{ds_id}/cases/import",
            files={"file": ("golden_set.csv", csv_path.read_bytes(), "text/csv")},
            headers=headers,
        )
        r.raise_for_status()
        print(f"  导入评测用例：{r.json()['imported']} 条")
    else:
        print(f"  复用已有评测用例：{total} 条")
    return ds_id


def wait_runs(client: httpx.Client, headers: dict, run_ids: list[int]) -> None:
    pending = set(run_ids)
    deadline = time.time() + 300
    while pending and time.time() < deadline:
        runs = {r["id"]: r for r in client.get("/api/v1/eval/runs", headers=headers).json()}
        for rid in list(pending):
            state = runs.get(rid, {}).get("status")
            if state in {"done", "failed"}:
                print(f"  run#{rid} {state} faithfulness={runs[rid].get('metrics', {}).get('faithfulness')}")
                pending.discard(rid)
        if pending:
            time.sleep(2)
    if pending:
        raise RuntimeError(f"评测 run 超时未完成: {sorted(pending)}")


def main() -> int:
    from scripts.gen_golden_set import generate

    csv_path = generate(ROOT / "tests/data/golden_set.csv")
    client = httpx.Client(base_url=BASE, timeout=TIMEOUT)

    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    if login.status_code != 200:
        print(f"[FAIL] 登录失败 HTTP {login.status_code}: {login.text[:200]}")
        return 1
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    print("[1/4] 准备知识库与文档（真实上传 + 后台解析）")
    kb_ids: dict[str, int] = {}
    for name, content in DOCS.items():
        kb_id = ensure_kb(client, headers, name)
        ensure_doc(client, headers, kb_id, f"{name}.txt", content)
        kb_ids[name] = kb_id
        print(f"  {name} → kb_id={kb_id} 文档就绪")
    opt_id = ensure_kb(client, headers, "产品手册-优化切分", chunk_size=80, chunk_overlap=10)
    ensure_doc(client, headers, opt_id, "产品手册.txt", DOCS["产品手册"])
    kb_ids["优化切分"] = opt_id
    print(f"  产品手册-优化切分 → kb_id={opt_id} 文档就绪")

    print("[2/4] 准备黄金评测集与用例")
    ds_id = ensure_dataset(client, headers, csv_path)

    print("[3/4] 运行两次真实评测（基线 / 优化切分），写入 MySQL + 看板")
    run_ids = []
    for label, kid in (("基线", kb_ids["产品手册"]), ("优化切分", opt_id)):
        r = client.post(
            "/api/v1/eval/runs",
            json={"kb_id": kid, "dataset_id": ds_id, "config": {"top_k": 4}},
            headers=headers,
        )
        r.raise_for_status()
        run_ids.append(r.json()["run_id"])
        print(f"  {label} 已启动 run_id={run_ids[-1]}")
    wait_runs(client, headers, run_ids)

    print("[4/4] 汇总")
    kbs = client.get("/api/v1/kb", headers=headers).json()
    runs = client.get("/api/v1/eval/runs", headers=headers).json()
    print(f"  知识库 {len(kbs)} 个，评测 run {len(runs)} 个，用例数据集 ds_id={ds_id}")
    print("  现在打开 http://localhost:5173 即可在页面上看到全部数据。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
