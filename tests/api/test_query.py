"""T3-F1/F2/F3/F4 + T3-O1：SSE 流、拒答、引用、空库、trace。"""

import json

import pytest

from app.core.observability import tracer


@pytest.fixture
def kb_with_doc(client, auth_headers, unique_name):
    kb = client.post(
        "/api/v1/kb",
        json={"name": unique_name, "chunk_size": 200, "chunk_overlap": 20},
        headers=auth_headers,
    ).json()["id"]
    up = client.post(
        f"/api/v1/kb/{kb}/documents",
        files={
            "file": (
                "faq.txt",
                "产品保修期为整机一年。退款需在订单页提交申请。".encode("utf-8"),
                "text/plain",
            )
        },
        headers=auth_headers,
    )
    assert up.status_code == 201
    return kb


def parse_sse(text: str) -> tuple[list[str], list[dict] | None, bool]:
    deltas: list[str] = []
    citations: list[dict] | None = None
    done = False
    for line in text.splitlines():
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload == "[DONE]":
            done = True
        else:
            data = json.loads(payload)
            if "delta" in data:
                deltas.append(data["delta"])
            if "citations" in data:
                citations = data["citations"]
    return deltas, citations, done


def test_sse_stream_and_citations(client, auth_headers, kb_with_doc):
    """T3-F1/F3：流式 delta 有序、citations 与 [DONE] 齐全。"""
    resp = client.post(
        "/api/v1/query",
        json={"kb_id": kb_with_doc, "question": "产品保修期多久？", "top_k": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    deltas, citations, done = parse_sse(resp.text)
    assert deltas
    assert "".join(deltas).strip()
    assert done
    assert citations and 1 <= len(citations) <= 4
    assert all("source" in c and "score" in c for c in citations)
    assert tracer.spans_named("retrieve")
    assert tracer.spans_named("generation")


def test_out_of_scope_question(client, auth_headers, kb_with_doc):
    """T3-F2：资料外问题回答"资料中未提及"。"""
    resp = client.post(
        "/api/v1/query",
        json={"kb_id": kb_with_doc, "question": "公司年度利润是多少？"},
        headers=auth_headers,
    )
    deltas, _, done = parse_sse(resp.text)
    assert done
    assert "资料中未提及" in "".join(deltas)


def test_empty_kb(client, auth_headers, unique_name):
    """T3-F4：空知识库明确报错，不返回 500。"""
    kb = client.post("/api/v1/kb", json={"name": unique_name}, headers=auth_headers).json()["id"]
    resp = client.post("/api/v1/query", json={"kb_id": kb, "question": "你好"}, headers=auth_headers)
    assert resp.status_code == 400
    assert resp.json()["code"] == 4004


def test_debug_uses_same_retrieve(client, auth_headers, kb_with_doc):
    """T5-F2：调试台与问答复用同一检索实现。"""
    q = {"kb_id": kb_with_doc, "question": "保修期", "top_k": 4}
    debug = client.post("/api/v1/retrieve/debug", json=q, headers=auth_headers)
    assert debug.status_code == 200
    hits = debug.json()
    assert hits and hits[0]["score"] >= hits[-1]["score"]
    query = client.post("/api/v1/query", json=q, headers=auth_headers)
    _, citations, _ = parse_sse(query.text)
    assert {c["chunk_id"] for c in citations} == {h["chunk_id"] for h in hits}
