"""切分策略（PRD 模块 2）。参数化，metadata 带 source/page_no。"""

from __future__ import annotations

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.errors import BAD_REQUEST, AppError


def split_docs(
    docs: list[Document],
    chunk_size: int = 500,
    chunk_overlap: int = 50,
    *,
    filename: str = "document",
) -> list[Document]:
    if chunk_overlap >= chunk_size:
        raise AppError(BAD_REQUEST, "chunk_overlap 必须小于 chunk_size")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", "。", "，", " "],
        length_function=len,
        add_start_index=True,
    )
    chunks = splitter.split_documents(docs)
    for i, chunk in enumerate(chunks):
        page = chunk.metadata.get("page")
        if page is None:
            page = chunk.metadata.get("page_no", 1)
        chunk.metadata["page_no"] = page
        chunk.metadata["source"] = f"{filename}#p{page}"
        chunk.metadata["seq"] = i
    return chunks
