"""生成 100 条黄金集 CSV（问题均能在演示资料中找到依据）。"""

from pathlib import Path

ROWS = [
    ("整机保修期是多久？", "整机保修一年", "doc_001"),
    ("保修期从什么时候开始计算？", "自购买之日起", "doc_001"),
    ("退款应该在哪个页面提交？", "订单页", "doc_002"),
    ("退款处理需要多久？", "7 个工作日", "doc_002"),
    ("年假按什么标准计算？", "按司龄每满一年增加一天", "doc_003"),
    ("试用期有年假吗？", "试用期不享受年假", "doc_003"),
    ("产品手册包含哪些章节？", "安装、使用与维护", "doc_001"),
    ("售后客服的工作时间？", "9:00-18:00", "doc_002"),
]


def generate(path: str | Path, count: int = 100) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["question,reference_answer,reference_doc_ids"]
    for i in range(count):
        q, a, d = ROWS[i % len(ROWS)]
        lines.append(f"{q},{a},{d}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    return path


if __name__ == "__main__":
    generate(Path(__file__).resolve().parents[1] / "tests/data/golden_set.csv")
