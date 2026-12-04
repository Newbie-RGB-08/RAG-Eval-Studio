"""Embedding 适配层。

- api：OpenAI 兼容 /embeddings（生产）
- fake：确定性哈希向量（测试 / 离线开发），维度严格等于 EMBEDDING_DIM
"""

from __future__ import annotations

import hashlib
import math

import httpx

from app.core.config import get_settings

settings = get_settings()


def _unit(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeEmbedding:
    """确定性 1024 维伪向量：相同文本必得相同向量，语义相近文本有较高余弦相似度。"""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or settings.EMBEDDING_DIM

    def _embed(self, text: str) -> list[float]:
        # 字符级 token 频率哈希：共享字符越多，余弦越接近
        vec = [0.0] * self.dim
        chars = [c for c in text if not c.isspace()]
        for c in chars:
            idx = int.from_bytes(hashlib.md5(c.encode("utf-8")).digest()[:4], "big") % self.dim
            vec[idx] += 1.0
        # 加入 bigram 提升区分度
        for a, b in zip(chars, chars[1:], strict=False):
            idx = int.from_bytes(hashlib.md5(f"{a}{b}".encode("utf-8")).digest()[:4], "big") % self.dim
            vec[idx] += 0.5
        return _unit(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class APIEmbedding:
    def __init__(self) -> None:
        self.dim = settings.EMBEDDING_DIM
        self.base_url = settings.EMBEDDING_BASE_URL.rstrip("/")
        self.model = settings.EMBEDDING_MODEL

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.base_url}/embeddings",
                headers={
                    "Authorization": f"Bearer {settings.EMBEDDING_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"model": self.model, "input": texts},
            )
        resp.raise_for_status()
        vectors = [item["embedding"] for item in sorted(resp.json()["data"], key=lambda d: d["index"])]
        for vec in vectors:
            if len(vec) != self.dim:
                raise ValueError(f"向量维度不匹配: 配置 {self.dim}, 实际 {len(vec)}")
        return [_unit(v) for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]


def build_embedding():
    if settings.is_test or settings.EMBEDDING_MODE == "fake":
        return FakeEmbedding()
    return APIEmbedding()
