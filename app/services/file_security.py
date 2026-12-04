"""文件名安全清洗（G5）：去除路径、特殊字符，长度截断，保留扩展名。"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md"}


def safe_filename(raw: str, max_len: int = 120) -> str:
    """清洗上传文件名：禁止路径穿越、控制字符与 Windows 非法字符。"""
    name = Path(raw.replace("\\", "/")).name  # 丢弃任意目录部分
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\.{2,}", ".", name)  # 折叠连续点，杜绝 .. 形式
    name = name.strip(" .")
    if not name:
        name = "unnamed"
    if len(name) > max_len:
        stem, dot, suffix = name.rpartition(".")
        if dot and len(suffix) <= 10:
            name = stem[: max_len - len(suffix) - 1] + "." + suffix
        else:
            name = name[:max_len]
    return name


def suffix_of(name: str) -> str:
    return Path(name).suffix.lower()


def sniff_suffix(data: bytes) -> str | None:
    """基于文件头判断真实类型，识别伪造后缀（G5）。"""
    if data.startswith(b"%PDF-"):
        return ".pdf"
    return None
