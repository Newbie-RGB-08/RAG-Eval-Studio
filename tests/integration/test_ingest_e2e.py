"""T2-D1/D2：双库一致性、向量维度、故障回滚与重建。"""

import pytest

from app.models import KB, ChunkMeta, Document
from app.services.container import Services
from app.services.embed import delete_chunks_for_doc, embed_and_store


def test_double_store_consistency(services: Services, db):
    """先 MySQL 后向量库；任一失败时 document=failed 且无残留。"""
    kb = KB(name="consistency", chunk_size=100, chunk_overlap=10)
    db.add(kb)
    db.commit()
    doc = Document(kb_id=kb.id, filename="a.txt", minio_key="dummy", status="parsing")
    db.add(doc)
    db.commit()

    from langchain_core.documents import Document as LCDoc

    chunks = [LCDoc(page_content="保修一年", metadata={"seq": 0, "page_no": 1, "source": "a.txt#p1"})]
    count = embed_and_store(chunks, kb.id, doc.id, db, services)
    assert count == 1
    assert services.vectors.search(services.embedding.embed_query("保修"), kb.id, 4)

    class BrokenVectorStore:
        def add(self, *args, **kwargs):
            raise RuntimeError("vector write failed")

        def delete_by_doc(self, ids):
            pass

    broken = Services(
        llm=services.llm,
        judge=services.judge,
        embedding=services.embedding,
        vectors=BrokenVectorStore(),
        objects=services.objects,
    )
    # 故障注入前清理第一次成功写入的数据，确保断言针对本次事务
    delete_chunks_for_doc(db, doc.id, services)
    with pytest.raises(RuntimeError):
        embed_and_store(chunks, kb.id, doc.id, db, broken)
    db.refresh(doc)
    assert doc.status == "failed"
    assert db.query(ChunkMeta).filter_by(doc_id=doc.id).count() == 0


def test_dimension_validation(services: Services):
    """T2-D2：维度不符立即拒绝。"""
    with pytest.raises(ValueError):
        services.vectors.add(999999, 1, [0.1, 0.2])
