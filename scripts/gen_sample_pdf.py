"""生成 20 页中文测试 PDF（可复现）。"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def generate(path: str | Path, pages: int = 20) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for i in range(1, pages + 1):
        c.setFont("Helvetica", 14)
        c.drawString(72, height - 72, f"Product Manual Page {i}")
        c.setFont("Helvetica", 11)
        c.drawString(72, height - 100, f"第 {i} 页：整机保修一年，保修期自购买之日起计算。")
        c.drawString(72, height - 120, f"Section {i}: warranty period is 12 months.")
        c.showPage()
    c.save()
    return path


if __name__ == "__main__":
    generate(Path(__file__).resolve().parents[1] / "tests/data/sample_20p.pdf")
