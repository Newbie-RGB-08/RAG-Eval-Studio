"""T2-F4：切分参数化与重叠。"""

from langchain_core.documents import Document

from app.services.splitter import split_docs


def test_chunk_size_and_overlap():
    """T2-F4：每块不超 chunk_size，相邻块存在重叠，metadata 完整。"""
    text = ("产品保修期为一年。" * 80) + "\n\n" + ("退款需在订单页提交。" * 80)
    docs = [Document(page_content=text, metadata={"page": 3, "source": "manual.pdf"})]
    chunks = split_docs(docs, chunk_size=200, chunk_overlap=20, filename="manual.pdf")
    assert len(chunks) > 1
    assert all(len(c.page_content) <= 200 for c in chunks)
    assert all(c.metadata["source"].startswith("manual.pdf#p") for c in chunks)
    assert all(c.metadata["page_no"] == 3 for c in chunks)
    assert chunks[0].metadata["start_index"] == 0
    # 相邻块应存在重叠内容
    assert any(chunks[i].page_content[-10:] in chunks[i + 1].page_content for i in range(len(chunks) - 1))


def test_params_change_content():
    """T2-F4：参数变化真实生效。"""
    text = "段落内容。" * 200
    docs = [Document(page_content=text, metadata={"page": 1})]
    small = split_docs(docs, 100, 10, filename="a.txt")
    large = split_docs(docs, 300, 30, filename="a.txt")
    assert len(small) > len(large)
