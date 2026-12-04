"""向量化与双库写入（PRD 模块 3 / 6.2 一致性约定）。

写顺序固定：先写 MySQL chunk_meta 拿自增 id → 用该 id 写向量库 → 两库都成功后更新 document。
任一失败：回滚 chunk_meta、删除已写向量、document 置 failed。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ChunkMeta, Document
from app.services.container import Services

settings = get_settings()


def delete_chunks_for_doc(db: Session, doc_id: int, services: Services) -> None:
    ids = [c.id for c in db.query(ChunkMeta).filter_by(doc_id=doc_id).all()]
    services.vectors.delete_by_doc(ids)
    db.query(ChunkMeta).filter_by(doc_id=doc_id).delete()
    db.commit()


def embed_and_store(
    chunks,
    kb_id: int,
    doc_id: int,
    db: Session,
    services: Services,
    *,
    batch_size: int = 32,
) -> int:
    texts = [c.page_content for c in chunks]
    vectors = services.embedding.embed_documents(texts)
    if len(vectors) != len(chunks):
        raise RuntimeError("embedding 返回数量与 chunk 数量不一致")

    written_ids: list[int] = []
    try:
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            vec_batch = vectors[start : start + batch_size]
            for i, (chunk, vec) in enumerate(zip(batch, vec_batch, strict=False), start=start):
                meta = ChunkMeta(
                    doc_id=doc_id,
                    kb_id=kb_id,
                    seq=int(chunk.metadata.get("seq", i)),
                    content=chunk.page_content,
                    tokens=len(chunk.page_content),
                    page_no=chunk.metadata.get("page_no"),
                    source=chunk.metadata.get("source"),
                )
                db.add(meta)
                db.flush()  # 拿到自增 id
                written_ids.append(meta.id)
                services.vectors.add(meta.id, kb_id, vec)
        doc = db.query(Document).get(doc_id)
        doc.chunk_count = len(written_ids)
        doc.status = "ready"
        doc.error_msg = None
        db.commit()
        return len(written_ids)
    except Exception:
        db.rollback()
        services.vectors.delete_by_doc(written_ids)
        doc = db.query(Document).get(doc_id)
        if doc:
            doc.status = "failed"
            doc.error_msg = "向量化入库失败"
            db.commit()
        raise


def rebuild_document(doc_id: int, services: Services) -> int:
    """重建向量：复用已有原文（从对象存储取回并重新解析切分）。"""
    from app.services.ingest import process_document_task

    return process_document_task(doc_id, services)
