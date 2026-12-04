"""文档上传、解析与异步处理（PRD 模块 1）。"""

from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document as LCDocument
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import FILE_TOO_LARGE, NOT_FOUND, UNSUPPORTED_FILE, AppError
from app.models import KB
from app.models import Document as DocModel
from app.services.container import Services
from app.services.embed import delete_chunks_for_doc, embed_and_store
from app.services.file_security import ALLOWED_SUFFIXES, sniff_suffix, suffix_of
from app.services.splitter import split_docs

settings = get_settings()


def parse_document(data: bytes, suffix: str, filename: str) -> list[LCDocument]:
    """解析 PDF/TXT/MD，返回带 page metadata 的 Document 列表。"""
    if suffix == ".pdf":
        import io

        reader = PdfReader(io.BytesIO(data))
        docs = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            docs.append(LCDocument(page_content=text, metadata={"page": i, "source": filename}))
        return docs
    if suffix in {".txt", ".md"}:
        text = None
        for encoding in ("utf-8", "gbk", "utf-16"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("文本编码无法识别")
        return [LCDocument(page_content=text, metadata={"page": 1, "source": filename})]
    raise ValueError(f"Unsupported suffix: {suffix}")


def upload_document(
    kb_id: int,
    filename: str,
    data: bytes,
    services: Services,
    db,
) -> int:
    """上传入口：安全校验 → 对象存储 → document 记录 → 同步/后台处理。"""
    kb = db.query(KB).get(kb_id)
    if kb is None:
        raise AppError(NOT_FOUND, "知识库不存在")
    clean = Path(filename).name
    suffix = suffix_of(clean)
    if suffix not in ALLOWED_SUFFIXES:
        raise AppError(UNSUPPORTED_FILE, f"仅支持 {sorted(ALLOWED_SUFFIXES)}")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise AppError(FILE_TOO_LARGE, f"文件超过 {settings.MAX_UPLOAD_BYTES // 1024 // 1024}MB")
    sniffed = sniff_suffix(data)
    # .pdf 必须有真实 PDF 文件头，否则拒绝（伪造后缀）
    if suffix == ".pdf" and sniffed != ".pdf":
        raise AppError(UNSUPPORTED_FILE, "文件内容与扩展名不符（伪造 PDF）")

    import uuid

    from app.services.file_security import safe_filename

    key = f"kb_{kb_id}/{uuid.uuid4().hex}_{safe_filename(clean)}"
    services.objects.put(key, data)
    doc = DocModel(kb_id=kb_id, filename=clean, minio_key=key, status="pending")
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return int(doc.id)


def process_document_task(doc_id: int, services: Services) -> int:
    """解析→切分→向量化。使用独立 session，供后台任务与测试同步调用。"""
    with SessionLocal() as db:
        doc = db.query(DocModel).get(doc_id)
        if doc is None:
            raise AppError(NOT_FOUND, "文档不存在")
        doc.status = "parsing"
        db.commit()
        try:
            suffix = suffix_of(doc.filename)
            data = services.objects.get(doc.minio_key)
            docs = parse_document(data, suffix, doc.filename)
            kb = db.query(KB).get(doc.kb_id)
            chunks = split_docs(
                docs,
                kb.chunk_size,
                kb.chunk_overlap,
                filename=doc.filename,
            )
            delete_chunks_for_doc(db, doc_id, services)
            return embed_and_store(chunks, doc.kb_id, doc_id, db, services)
        except Exception as exc:
            db.rollback()
            doc.status = "failed"
            doc.error_msg = str(exc)[:500]
            db.commit()
            raise
