"""向量存储适配层。

- PgVectorStore：生产，pgvector + HNSW 余弦索引（PRD 6.2）
- InMemoryVectorStore：测试 / 无 Docker 环境，同一接口、真实余弦计算（非跳过测试）
"""

from __future__ import annotations

from app.core.config import get_settings

settings = get_settings()


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.vectors: dict[int, list[float]] = {}
        self.kb_of: dict[int, int] = {}

    def add(self, chunk_id: int, kb_id: int, vector: list[float]) -> None:
        if len(vector) != settings.EMBEDDING_DIM:
            raise ValueError(f"向量维度不匹配: {len(vector)} != {settings.EMBEDDING_DIM}")
        self.vectors[chunk_id] = vector
        self.kb_of[chunk_id] = kb_id

    def search(self, query_vector: list[float], kb_id: int, top_k: int) -> list[tuple[int, float]]:
        scored: list[tuple[int, float]] = []
        for chunk_id, vec in self.vectors.items():
            if self.kb_of.get(chunk_id) != kb_id:
                continue
            dot = sum(a * b for a, b in zip(query_vector, vec, strict=False))
            scored.append((chunk_id, dot))  # 已归一化：点积 == 余弦相似度
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:top_k]

    def delete_by_doc(self, chunk_ids: list[int]) -> None:
        for cid in chunk_ids:
            self.vectors.pop(cid, None)
            self.kb_of.pop(cid, None)

    def clear(self) -> None:
        self.vectors.clear()
        self.kb_of.clear()


class PgVectorStore:
    def __init__(self) -> None:
        import psycopg

        self.dsn = settings.pg_dsn
        self._psycopg = psycopg

    def _conn(self):
        return self._psycopg.connect(self.dsn)

    def add(self, chunk_id: int, kb_id: int, vector: list[float]) -> None:
        if len(vector) != settings.EMBEDDING_DIM:
            raise ValueError(f"向量维度不匹配: {len(vector)} != {settings.EMBEDDING_DIM}")
        literal = "[" + ",".join(f"{v:.8f}" for v in vector) + "]"
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO chunk_embedding(chunk_id, kb_id, embedding) VALUES (%s, %s, %s::vector) "
                "ON CONFLICT (chunk_id) DO UPDATE SET kb_id=EXCLUDED.kb_id, embedding=EXCLUDED.embedding",
                (chunk_id, kb_id, literal),
            )

    def search(self, query_vector: list[float], kb_id: int, top_k: int) -> list[tuple[int, float]]:
        literal = "[" + ",".join(f"{v:.8f}" for v in query_vector) + "]"
        with self._conn() as conn, conn.cursor() as cur:
            # kb_id 冗余存储在向量表内，按库过滤；不 JOIN MySQL 侧的 chunk_meta（跨库不可 JOIN）
            cur.execute(
                """SELECT chunk_id, 1 - (embedding <=> %s::vector) AS score
                   FROM chunk_embedding
                   WHERE kb_id = %s
                   ORDER BY embedding <=> %s::vector
                   LIMIT %s""",
                (literal, kb_id, literal, top_k),
            )
            return [(int(r[0]), float(r[1])) for r in cur.fetchall()]

    def delete_by_doc(self, chunk_ids: list[int]) -> None:
        if not chunk_ids:
            return
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM chunk_embedding WHERE chunk_id = ANY(%s)", (chunk_ids,))

    def clear(self) -> None:
        raise NotImplementedError("禁止在生产环境清空向量库")


def build_vector_store():
    return InMemoryVectorStore() if settings.is_test else PgVectorStore()
