"""W2 接口测试：知识库、上传、状态、非法文件。"""

import pytest

from app.core.database import SessionLocal
from app.models import ChunkMeta, Document


@pytest.fixture
def kb_id(client, auth_headers, unique_name):
    resp = client.post(
        "/api/v1/kb",
        json={"name": unique_name, "chunk_size": 200, "chunk_overlap": 20},
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_kb_crud_and_validation(client, auth_headers, unique_name):
    """T2-F3 前置：KB 参数化与非法参数校验。"""
    bad = client.post(
        "/api/v1/kb",
        json={"name": unique_name, "chunk_size": 100, "chunk_overlap": 100},
        headers=auth_headers,
    )
    assert bad.status_code == 400

    ok = client.post("/api/v1/kb", json={"name": unique_name}, headers=auth_headers)
    assert ok.status_code == 201
    listing = client.get("/api/v1/kb", headers=auth_headers)
    assert any(item["name"] == unique_name for item in listing.json())


def test_upload_txt_and_status(client, auth_headers, kb_id):
    """T2-F1/F3：TXT 上传解析，状态 ready，chunk_count>0。"""
    resp = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("manual.txt", "整机保修一年。这是售后条款。".encode("utf-8"), "text/plain")},
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    doc_id = resp.json()["document_id"]
    status = client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers).json()
    assert status["status"] == "ready", status
    assert status["chunk_count"] > 0
    with SessionLocal() as db:
        assert db.query(ChunkMeta).filter_by(doc_id=doc_id).count() == status["chunk_count"]


def test_reject_illegal_files(client, auth_headers, kb_id):
    """T2-F2：非法后缀、伪造后缀、超限文件。"""
    exe = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("evil.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=auth_headers,
    )
    assert exe.status_code == 400
    assert exe.json()["code"] == 4001

    fake = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("fake.pdf", b"MZ\x90\x00", "application/pdf")},
        headers=auth_headers,
    )
    assert fake.status_code == 400

    big = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("big.txt", b"x" * (51 * 1024 * 1024), "text/plain")},
        headers=auth_headers,
    )
    assert big.status_code == 400
    assert big.json()["code"] == 4002


def test_list_documents_by_kb(client, auth_headers, unique_name, kb_id):
    """页面交互：上传后文档列表可见解析状态、chunk_count，且按 KB 隔离。"""
    for name in ("a.txt", "b.txt"):
        resp = client.post(
            f"/api/v1/kb/{kb_id}/documents",
            files={"file": (name, "整机保修一年，售后条款说明。".encode("utf-8"), "text/plain")},
            headers=auth_headers,
        )
        assert resp.status_code == 201, resp.text
    other = client.post("/api/v1/kb", json={"name": unique_name + "-other"}, headers=auth_headers)
    assert other.status_code == 201
    client.post(
        f"/api/v1/kb/{other.json()['id']}/documents",
        files={"file": ("other.txt", "其他知识库内容。".encode("utf-8"), "text/plain")},
        headers=auth_headers,
    )

    listing = client.get(f"/api/v1/kb/{kb_id}/documents", headers=auth_headers)
    assert listing.status_code == 200, listing.text
    docs = listing.json()
    assert len(docs) == 2, docs
    assert {d["filename"] for d in docs} == {"a.txt", "b.txt"}
    assert all(d["status"] == "ready" and d["chunk_count"] > 0 for d in docs), docs
    assert all("error_msg" in d and "created_at" in d for d in docs)


def test_path_traversal_filename(client, auth_headers, kb_id):
    """T2-S1：路径穿越文件名不产生越界对象 key。"""
    resp = client.post(
        f"/api/v1/kb/{kb_id}/documents",
        files={"file": ("../../secret.txt", b"content", "text/plain")},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    doc_id = resp.json()["document_id"]
    with SessionLocal() as db:
        doc = db.query(Document).get(doc_id)
    assert "/" not in doc.minio_key.split("/")[-1]
    assert ".." not in doc.minio_key
