"""CSV 导入：UTF-8 / GBK 编码兼容，返回成功条数与失败行号（PRD 模块 6）。"""

from __future__ import annotations

import csv
import io


def parse_csv(data: bytes) -> tuple[list[dict], list[int]]:
    text = None
    for enc in ("utf-8-sig", "gbk", "utf-16"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("CSV 编码无法识别")
    reader = csv.DictReader(io.StringIO(text))
    expected = {"question", "reference_answer", "reference_doc_ids"}
    if not reader.fieldnames or not expected.issubset(set(reader.fieldnames)):
        raise ValueError("CSV 缺少必要表头: question,reference_answer,reference_doc_ids")

    rows: list[dict] = []
    failed_rows: list[int] = []
    for line_no, row in enumerate(reader, start=2):
        question = (row.get("question") or "").strip()
        if not question:
            failed_rows.append(line_no)
            continue
        rows.append(
            {
                "question": question,
                "reference_answer": (row.get("reference_answer") or "").strip() or None,
                "reference_doc_ids": (row.get("reference_doc_ids") or "").strip() or None,
            }
        )
    return rows, failed_rows
