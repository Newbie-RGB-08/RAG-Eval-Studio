-- pgvector 初始化（幂等，可重复执行）
CREATE EXTENSION IF NOT EXISTS vector;

-- kb_id 冗余存储在向量表内：检索按库过滤，避免跨库 JOIN MySQL 侧 chunk_meta
-- embedding 维度须与应用配置 EMBEDDING_DIM 一致（默认 1024，应用层写入前校验）
CREATE TABLE IF NOT EXISTS chunk_embedding (
  chunk_id BIGINT PRIMARY KEY,
  kb_id BIGINT NOT NULL,
  embedding vector(1024) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_emb_cosine
  ON chunk_embedding USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_emb_kb
  ON chunk_embedding (kb_id);
