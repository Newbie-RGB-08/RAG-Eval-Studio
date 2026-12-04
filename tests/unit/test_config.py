"""T1-F4/F5：配置集中、密钥不硬编码、.env.example 字段完整。"""

from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
ROOT = Path(__file__).resolve().parents[2]


def test_no_hardcoded_api_keys():
    """T1-F4：app/ 下不得出现真实 key 前缀。"""
    offenders = []
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for marker in ("sk-", "pk-lf-", "BEGIN RSA PRIVATE KEY"):
            if marker in text:
                offenders.append(f"{path}:{marker}")
    assert offenders == [], offenders


def test_env_example_covers_settings():
    """T1-F5：.env.example 覆盖 Settings 中全部字段。"""
    from app.core.config import Settings

    example = ROOT / ".env.example"
    assert example.exists(), "缺少 .env.example"
    content = example.read_text(encoding="utf-8")
    fields = set(Settings.model_fields.keys())
    listed = {
        line.split("=", 1)[0].strip()
        for line in content.splitlines()
        if "=" in line and not line.startswith("#")
    }
    missing = fields - listed
    assert not missing, f".env.example 缺少字段: {sorted(missing)}"
