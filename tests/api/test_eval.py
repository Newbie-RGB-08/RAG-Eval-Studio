"""T4-F1/F2/F3/F4：评测集、CSV、run、看板接口。"""

import pytest

from app.core.database import SessionLocal
from app.models import EvalResult, EvalRun


@pytest.fixture
def kb_with_doc(client, auth_headers, unique_name):
    kb = client.post(
        "/api/v1/kb",
        json={"name": unique_name, "chunk_size": 200, "chunk_overlap": 20},
        headers=auth_headers,
    ).json()["id"]
    client.post(
        f"/api/v1/kb/{kb}/documents",
        files={
            "file": (
                "faq.txt",
                "整机保修一年。退款需在订单页提交。".encode("utf-8"),
                "text/plain",
            )
        },
        headers=auth_headers,
    )
    return kb


@pytest.fixture
def dataset_id(client, auth_headers, unique_name):
    ds = client.post("/api/v1/eval/datasets", json={"name": unique_name}, headers=auth_headers)
    assert ds.status_code == 201, ds.text
    return ds.json()["id"]


def test_csv_import_and_pagination(client, auth_headers, dataset_id):
    """T4-F1：UTF-8/GBK 导入、失败行、分页。"""
    csv_utf8 = (
        "question,reference_answer,reference_doc_ids\n"
        "保修期?,一年,doc1\n"
        ",空问题,doc2\n"
        "退款流程?,订单页提交,doc3\n"
    ).encode("utf-8")
    resp = client.post(
        f"/api/v1/eval/datasets/{dataset_id}/cases/import",
        files={"file": ("cases.csv", csv_utf8, "text/csv")},
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["imported"] == 2
    assert body["failed_rows"] == [3]

    csv_gbk = "question,reference_answer,reference_doc_ids\n中文问题,答案,doc4\n".encode("gbk")
    gb = client.post(
        f"/api/v1/eval/datasets/{dataset_id}/cases/import",
        files={"file": ("gbk.csv", csv_gbk, "text/csv")},
        headers=auth_headers,
    )
    assert gb.status_code == 200
    assert gb.json()["imported"] == 1

    listing = client.get(f"/api/v1/eval/datasets/{dataset_id}/cases?page=1&size=2", headers=auth_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 3
    assert len(listing.json()["items"]) == 2


def test_run_flow_and_board(client, auth_headers, kb_with_doc, dataset_id):
    """T4-F2/F3：run 异步执行完成，metrics 与 worst_cases 可查。"""
    client.post(
        f"/api/v1/eval/datasets/{dataset_id}/cases",
        json={
            "cases": [
                {"question": "保修期多久？", "reference_answer": "一年"},
                {"question": "公司利润多少？", "reference_answer": "未提及"},
            ]
        },
        headers=auth_headers,
    )
    run = client.post(
        "/api/v1/eval/runs",
        json={"kb_id": kb_with_doc, "dataset_id": dataset_id, "config": {"top_k": 4}},
        headers=auth_headers,
    )
    assert run.status_code == 201, run.text
    run_id = run.json()["run_id"]
    detail = client.get(f"/api/v1/eval/runs/{run_id}", headers=auth_headers).json()
    assert detail["status"] == "done"
    assert detail["metrics"]["count"] == 2
    assert 0 <= detail["metrics"]["faithfulness"] <= 1
    assert len(detail["worst_cases"]) <= 10
    with SessionLocal() as db:
        assert db.query(EvalResult).filter_by(run_id=run_id).count() == 2
    listing = client.get("/api/v1/eval/runs", headers=auth_headers)
    assert any(r["id"] == run_id for r in listing.json())


def test_strategy_recorded(client, auth_headers, kb_with_doc, dataset_id):
    """T4-F4：strategy_json 记录参数，两次实验可区分。"""
    for top_k in (2, 6):
        run = client.post(
            "/api/v1/eval/runs",
            json={
                "kb_id": kb_with_doc,
                "dataset_id": dataset_id,
                "config": {"top_k": top_k, "chunk_size": 200},
            },
            headers=auth_headers,
        )
        assert run.status_code == 201
        run_id = run.json()["run_id"]
        detail = client.get(f"/api/v1/eval/runs/{run_id}", headers=auth_headers).json()
        assert detail["strategy"]["top_k"] == top_k
        assert detail["strategy"]["chunk_size"] == 200
    with SessionLocal() as db:
        assert db.query(EvalRun).filter_by(kb_id=kb_with_doc).count() >= 2
