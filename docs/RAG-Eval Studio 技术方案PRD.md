# RAG-Eval Studio 技术方案 PRD

> **产品需求 + 可执行开发方案**：企业级 RAG 知识库问答与评测平台
> 版本：v1.0（第一版 / P0 最小可用版）
> 编写日期：2026-11-25
> 适用对象：开发者本人 / 协作开发
> 设计原则：先做出"上传文档 → 能问答 → 能看到引用 → 能跑出分数"的完整闭环；混合检索、RAGAS 五指标、Agentic RAG 等深层能力放进 P1/P2。

---

## 目录

1. [项目概述](#1-项目概述)
2. [术语与概念对齐](#2-术语与概念对齐)
3. [总体架构设计](#3-总体架构设计)
4. [公共底座（三项目复用部分）](#4-公共底座三项目复用部分)
5. [开发环境与部署](#5-开发环境与部署)
6. [数据模型详细设计](#6-数据模型详细设计)
7. [核心模块详细实现（P0）](#7-核心模块详细实现p0)
8. [API 接口详细定义](#8-api-接口详细定义)
9. [前端页面设计](#9-前端页面设计)
10. [可观测埋点设计（Langfuse）](#10-可观测埋点设计langfuse)
11. [开发任务拆解（WBS）](#11-开发任务拆解wbs)
12. [测试与验收方案](#12-测试与验收方案)
13. [功能分级清单（P0/P1/P2）](#13-功能分级清单p0p1p2)
14. [风险与规避](#14-风险与规避)
15. [附录](#15-附录)

---

## 1. 项目概述

### 1.1 一句话定位

既是"一个可真实使用的企业知识库问答系统"，又是"一套能评测它自己的测试平台"——一鱼两吃：既展示 AI 应用开发能力，又展示 RAG 专项测试能力。

### 1.2 第一版目标（P0）

| 目标 | 说明 | 可量化产出 |
|---|---|---|
| 知识库可问答 | 上传文档后能基于文档内容回答，带引用 | 传 1 份 PDF 即可问答 |
| 过程可观测 | 检索到什么、生成了什么、花了多少 token/时间都能看到 | Langfuse 每次问答一条 trace |
| 效果可评测 | 手工评测集 + 单指标打分，能量化"好不好" | 100 条黄金集跑出平均分 |
| 优化可对比 | 改参数前后分数变化可见 | 基线 0.80 → 优化后 0.9x |

### 1.3 范围边界

- **本期做（P0）**：PDF/TXT/MD 解析、递归切分、单路向量检索、SSE 流式问答、引用溯源、手工/CSV 评测集、Faithfulness 单指标评测、召回调试台、分数看板、Langfuse trace、预置演示数据。
- **本期不做**：OCR 扫描件、Word/Excel、混合检索（BM25+RRF）、Rerank、查询改写、父子分块、Agentic RAG、RAGAS 五指标全量、L0–L5 分层归因、CI 门禁、badcase 自动沉淀。这些列入 P1/P2。

### 1.4 成功标准（Definition of Done）

1. `docker compose up -d` 一键拉起全部服务，浏览器能访问前端。
2. 上传一个 20 页 PDF，状态变 `ready`，`chunk_count > 0`。
3. 提问后前端逐字流式显示，回答带 `[1][2]` 引用且可展开看到原文。
4. 100 条黄金集一键评测，出平均分 + 最差 10 条明细。
5. 修改切分参数重跑，看板能看到分数变化。
6. 每次问答/评测在 Langfuse 有完整 trace。
7. README 有架构图、启动命令、演示截图、真实分数数据。

---

## 2. 术语与概念对齐

| 术语 | 含义 | 本项目中的具体形态 |
|---|---|---|
| Chunk | 文档切分后的文本片段 | 递归切分，500 tokens / overlap 50 |
| Embedding | 文本向量化 | BGE-M3，1024 维 |
| 向量检索 | 按向量相似度找相关 chunk | pgvector 余弦距离，`&lt;=&gt;` 操作符 |
| Top-K | 取最相似的 K 条 | P0 取 K=4 |
| Context | 拼进 Prompt 的参考资料 | 4 条 chunk 正文 |
| Faithfulness | 忠实度：答案是否由给定资料支撑 | Judge 打 0/1 分 |
| LLM-as-a-Judge | 用大模型给大模型的输出打分 | 裁判模型（比被测高一档或不同源） |
| SSE | Server-Sent Events，服务端流式推送 | `text/event-stream` |
| 引用溯源 | 答案标注来源片段 | `[n]` 对应召回的第 n 条 chunk |
| RAGAS | RAG 评测框架，五指标 | P1 才全量接入，P0 只做忠实度 |

---

## 3. 总体架构设计

### 3.1 分层架构

```
┌──────────────────────────────────────────────────────────┐
│  前端层  Vue3 + Vite + Element Plus + ECharts            │
│  页面：知识库管理 / 问答 / 召回调试台 / 评测看板           │
└───────────────────────┬──────────────────────────────────┘
                        │ HTTP / SSE
┌───────────────────────▼──────────────────────────────────┐
│  API 层  FastAPI + Uvicorn                               │
│  main.py / api/v1/* / 中间件 / 异常统一处理               │
└───────────────────────┬──────────────────────────────────┘
                        │
┌───────────────────────▼──────────────────────────────────┐
│  服务层  services/                                        │
│  ingest(解析) → splitter(切分) → embed(向量) →           │
│  retrieve(检索) → generate(生成) → evaluate(评测)         │
└───────┬───────────────────────────────────┬──────────────┘
        │                                   │
┌───────▼──────────────┐        ┌───────────▼──────────────┐
│ AI 层                │        │ 存储层                    │
│ LangChain/LangGraph  │        │ MySQL(业务) Redis(缓存)   │
│ BGE-M3 Embedding     │        │ pgvector(向量) MinIO(文件) │
│ LLM / Judge LLM      │        │                           │
└──────────────────────┘        └───────────────────────────┘
        │
┌───────▼──────────────────────────────────────────────────┐
│  观测层  Langfuse（自托管或云免费额度）                    │
│  每次 LLM 调用 / 检索步骤 → trace + span                  │
└──────────────────────────────────────────────────────────┘
```

### 3.2 技术选型与版本（锁定版本，写进 requirements.txt）

| 类别 | 选型 | 版本建议 | 理由 |
|---|---|---|---|
| 语言 | Python | 3.11 | 生态成熟 |
| Web 框架 | FastAPI + Uvicorn | 0.110+ / 0.27+ | 异步 + 原生 SSE + 自动文档 |
| ORM | SQLAlchemy + Alembic | 2.0+ | 迁移管理 |
| 数据校验 | Pydantic | 2.x | FastAPI 原生 |
| 业务库 | MySQL | 8.0 | 事务稳定 |
| 向量库 | PostgreSQL + pgvector | pg16 / pgvector 0.7 | 余弦检索 + HNSW 索引 |
| 缓存/队列 | Redis | 7 | 任务状态、P1 换 Celery |
| 对象存储 | MinIO | RELEASE.2024+ | S3 兼容 |
| LLM 编排 | LangChain | 0.2+/0.3+ | 生态与 Loader 齐全 |
| Embedding | BGE-M3 | — | 中文效果好，1024 维 |
| 观测 | Langfuse | 2.x | 开源可自托管 |
| 前端 | Vue3 + Vite + Element Plus + ECharts | — | 团队熟悉 |
| CI | GitHub Actions | — | 基础 lint + test |

> **选型说明**：向量库用 pgvector 而非 Milvus，是为了减少一个中间件的运维成本，P0 规模够用；P1 若需千万级再评估迁移。裁判模型（Judge）在配置中与被测模型分开配置，至少做到"不同源或高一档"。

### 3.3 数据流

```
入库流：上传文件 → MinIO → 解析为 Document → 切分为 chunks
      → 批量 embed → 写 MySQL(chunk_meta) 拿 id → 写 pgvector(embedding)
问答流：问题 → embed → pgvector Top-K → 拼 Prompt → LLM astream
      → SSE 逐 token 推送 → 前端解析 [n] 渲染引用
评测流：数据集用例 → 逐条问答（不推流）→ 收集 answer+contexts
      → Judge 打忠实度 → 写 eval_result → 汇总 metrics → 看板
```

---

## 4. 公共底座（三项目复用部分）

> 项目一是第一个做的，因此底座在本项目中完整落地。项目二、三会复制 `app/core`、`app/api/v1/auth`（可选）、`docker-compose.yml` 的基础 service，不再改动底座代码。

### 4.1 后端目录结构

```
rag-eval-studio/
├── app/
│   ├── main.py                 # 入口：lifespan、路由注册、异常、CORS
│   ├── core/
│   │   ├── config.py           # Settings(pydantic-settings)：DB/Redis/MinIO/LLM/Langfuse
│   │   ├── database.py         # engine / SessionLocal / Base / get_db
│   │   ├── security.py         # JWT 签发校验、bcrypt 密码
│   │   ├── deps.py             # get_current_user 等依赖
│   │   └── observability.py    # Langfuse client 单例、callback factory
│   ├── models/                 # ORM：kb/document/chunk_meta/eval_*（见第6节）
│   ├── schemas/                # Pydantic 请求响应模型
│   ├── api/v1/                 # 路由：auth/kb/document/query/debug/eval
│   ├── services/
│   │   ├── ingest.py           # 解析
│   │   ├── splitter.py         # 切分
│   │   ├── embed.py            # 向量化
│   │   ├── retriever.py        # 检索
│   │   ├── generator.py        # 生成 + SSE
│   │   └── evaluator.py        # 评测运行 + Judge
│   └── tasks/                  # background_tasks 封装（P1 换 Celery）
├── alembic/                    # 迁移脚本
├── tests/                      # pytest 单测 + 接口测试
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

### 4.2 必须最先落地的底座能力清单

| # | 能力 | 落地位置 | 完成标志 |
|---|---|---|---|
| 1 | 配置集中管理 | `core/config.py` | 所有密钥来自 `.env` |
| 2 | 数据库连接池 + Session | `core/database.py` | 能建表、能 CRUD |
| 3 | JWT 登录（可简化） | `core/security.py` | 登录后拿 token 调接口 |
| 4 | 统一异常返回 | `main.py` 异常处理器 | 错误返回 `{code, msg}` 结构 |
| 5 | Langfuse 单例 | `core/observability.py` | 打一条测试 trace 能收到 |
| 6 | MinIO 封装 | services 内 util | 能上传/下载/列举 |
| 7 | LLM 网关封装 | `core/llm.py` | 配置模型名即可切换，含重试/超时 |

---

## 5. 开发环境与部署

### 5.1 `.env.example`（照此填 `.env`）

```ini
# 应用
APP_ENV=dev
SECRET_KEY=change-me-in-prod
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# MySQL
MYSQL_HOST=mysql
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=root
MYSQL_DB=aiqa

# Redis
REDIS_URL=redis://redis:6379/0

# MinIO
MINIO_ENDPOINT=http://minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=rag-docs

# PostgreSQL + pgvector
PG_HOST=postgres
PG_PORT=5432
PG_USER=postgres
PG_PASSWORD=postgres
PG_DB=vectordb

# LLM（被测模型，OpenAI 兼容接口，如 DeepSeek/Qwen）
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=sk-xxxx
LLM_MODEL=deepseek-chat
LLM_TEMPERATURE=0.3

# Judge 裁判模型（与被测不同源或高一档）
JUDGE_BASE_URL=https://api.deepseek.com/v1
JUDGE_API_KEY=sk-xxxx
JUDGE_MODEL=deepseek-reasoner
JUDGE_TEMPERATURE=0

# Embedding
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DIM=1024
EMBEDDING_MODE=api   # api 或 local

# Langfuse
LANGFUSE_PUBLIC_KEY=pk-xxxx
LANGFUSE_SECRET_KEY=sk-xxxx
LANGFUSE_HOST=http://langfuse:3000
```

### 5.2 docker-compose.yml（项目一完整版）

```yaml
version: "3.8"
services:
  api:
    build: .
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    env_file: .env
    volumes: ["./app:/app/app"]
    ports: ["8000:8000"]
    depends_on: [mysql, redis, minio, postgres]

  mysql:
    image: mysql:8.0
    environment:
      MYSQL_ROOT_PASSWORD: root
      MYSQL_DATABASE: aiqa
    volumes: ["mysql_data:/var/lib/mysql"]
    ports: ["3306:3306"]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  minio:
    image: minio/minio
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    volumes: ["minio_data:/data"]
    ports: ["9000:9000", "9001:9001"]

  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: vectordb
    volumes: ["pg_data:/var/lib/postgresql/data"]
    ports: ["5432:5432"]

  langfuse:
    image: langfuse/langfuse:2
    environment:
      DATABASE_URL: postgresql://postgres:postgres@langfuse-db:5432/postgres
      NEXTAUTH_SECRET: change-me
      NEXTAUTH_URL: http://localhost:3000
      SALT: change-me
    ports: ["3000:3000"]
    depends_on: [langfuse-db]

  langfuse-db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: postgres
    volumes: ["langfuse_data:/var/lib/postgresql/data"]

volumes:
  mysql_data:
  minio_data:
  pg_data:
  langfuse_data:
```

### 5.3 初始化步骤（按顺序执行）

```bash
# 1. 复制配置并填写
cp .env.example .env        # 填入真实 key

# 2. 拉起全部服务
docker compose up -d

# 3. 建 pgvector 扩展与表（进 postgres）
docker compose exec postgres psql -U postgres -d vectordb \
  -c "CREATE EXTENSION IF NOT EXISTS vector;" \
  -c "CREATE TABLE IF NOT EXISTS chunk_embedding (
       chunk_id BIGINT PRIMARY KEY, embedding vector(1024));" \
  -c "CREATE INDEX IF NOT EXISTS idx_emb_cosine
       ON chunk_embedding USING hnsw (embedding vector_cosine_ops);"

# 4. 跑 MySQL 迁移
alembic upgrade head

# 5. 建 MinIO bucket（用 mc 或控制台/Python 脚本）

# 6. 验证：打开 http://localhost:8000/docs 与 http://localhost:3000
```

---

## 6. 数据模型详细设计

### 6.1 MySQL 表（业务数据）

```sql
CREATE TABLE kb (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(128) NOT NULL,
  description TEXT,
  embedding_model VARCHAR(64) DEFAULT 'BGE-M3',
  chunk_size INT DEFAULT 500,
  chunk_overlap INT DEFAULT 50,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE document (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  kb_id BIGINT NOT NULL,
  filename VARCHAR(255) NOT NULL,
  minio_key VARCHAR(255) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending',  -- pending/parsing/ready/failed
  chunk_count INT DEFAULT 0,
  error_msg TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_doc_kb (kb_id)
);

CREATE TABLE chunk_meta (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  doc_id BIGINT NOT NULL,
  kb_id BIGINT NOT NULL,
  seq INT NOT NULL,                 -- 在文档中的顺序
  content TEXT NOT NULL,
  tokens INT,
  page_no INT,
  source VARCHAR(255),              -- 用于引用展示：文件名+页码
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_chunk_kb (kb_id),
  INDEX idx_chunk_doc (doc_id)
);

CREATE TABLE eval_dataset (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(128) NOT NULL,
  source VARCHAR(16) DEFAULT 'manual',  -- manual/csv(后续 auto/badcase)
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE eval_case (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  dataset_id BIGINT NOT NULL,
  question TEXT NOT NULL,
  reference_answer TEXT,
  reference_doc_ids VARCHAR(255),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_case_ds (dataset_id)
);

CREATE TABLE eval_run (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  kb_id BIGINT NOT NULL,
  dataset_id BIGINT NOT NULL,
  strategy_json JSON,               -- 记录本次的 chunk_size/top_k/模型等
  status VARCHAR(16) DEFAULT 'running',  -- running/done/failed
  metrics_json JSON,                -- {"faithfulness":0.86,"count":100,...}
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  finished_at DATETIME
);

CREATE TABLE eval_result (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  run_id BIGINT NOT NULL,
  case_id BIGINT NOT NULL,
  question TEXT,
  answer TEXT,
  retrieved_chunk_ids VARCHAR(255),
  score FLOAT,                      -- Faithfulness 0/1（P1 扩成多指标 JSON）
  judge_reason TEXT,
  latency_ms INT,
  INDEX idx_result_run (run_id)
);
```

### 6.2 PostgreSQL / pgvector 表

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE chunk_embedding (
  chunk_id BIGINT PRIMARY KEY,      -- 与 MySQL chunk_meta.id 对应
  embedding vector(1024) NOT NULL
);

-- HNSW 索引：余弦距离
CREATE INDEX idx_emb_cosine
  ON chunk_embedding USING hnsw (embedding vector_cosine_ops);
```

> **一致性约定**：写顺序固定为"先写 MySQL chunk_meta 拿到自增 id → 用该 id 写 pgvector"。任一失败则回滚并把 document 置为 `failed`，前端可点"重建向量"重试。切换 embedding 模型必须全量重建，配置里锁定 `embedding_model` 到 kb 表。

### 6.3 ORM 模型示例（SQLAlchemy 2.0）

```python
# app/models/kb.py
from sqlalchemy import String, Text, Integer, DateTime, BigInteger, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class KB(Base):
    __tablename__ = "kb"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    embedding_model: Mapped[str] = mapped_column(String(64), default="BGE-M3")
    chunk_size: Mapped[int] = mapped_column(Integer, default=500)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=50)
    created_at: Mapped = mapped_column(DateTime, default=func.now())
```

---

## 7. 核心模块详细实现（P0）

> 每个模块按"目标 → 输入/输出 → 实现步骤 → 关键代码 → 验收标准"给出。8 个模块按依赖顺序实现。

### 模块 1：文档上传与解析

- **目标**：把本地文件放进 MinIO，并解析成 LangChain `Document` 列表。
- **输入**：`POST /api/kb/{kb_id}/documents`（multipart file）；**输出**：`document_id`，解析异步进行。
- **支持格式**：P0 = PDF / TXT / MD；Word/Excel/OCR 列 P1/P2。

**实现步骤**：
1. 接口层校验后缀白名单与大小（如 ≤ 50MB），拒绝不支持格式并返回明确错误。
2. 生成 `minio_key = kb_{kb_id}/{uuid}_{filename}`，上传文件流到 MinIO。
3. 写 `document` 记录，status=`pending`，返回 id。
4. 用 `BackgroundTasks`（P0）触发 `parse_document`；状态 `pending → parsing → ready|failed`。
5. 解析结果落 `chunk_meta` 前先交给模块 2 切分。

**关键代码**：

```python
# app/services/ingest.py
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from fastapi import BackgroundTasks, UploadFile

ALLOWED = {".pdf", ".txt", ".md"}

def parse_document(local_path: str, suffix: str):
    if suffix == ".pdf":
        return PyPDFLoader(local_path).load()
    if suffix in {".txt", ".md"}:
        return TextLoader(local_path, autodetect_encoding=True).load()
    raise ValueError(f"Unsupported suffix: {suffix}")

async def upload_and_parse(kb_id: int, file: UploadFile, bg: BackgroundTasks, db, minio, settings):
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED:
        raise BadRequest(f"仅支持 {sorted(ALLOWED)}")
    key = f"kb_{kb_id}/{uuid4().hex}_{file.filename}"
    minio.put_object(settings.MINIO_BUCKET, key, file.file, file.size)
    doc = Document(kb_id=kb_id, filename=file.filename, minio_key=key, status="pending")
    db.add(doc); db.commit(); db.refresh(doc)
    bg.add_task(process_document_task, doc.id, suffix, key)
    return doc.id

def process_document_task(doc_id: int, suffix: str, minio_key: str):
    # 1. 置 parsing  2. 从 MinIO 下载到本地临时文件  3. parse_document
    # 4. 调 splitter 切分  5. 调 embed 入库  6. 更新 status=ready, chunk_count
    # 异常：更新 status=failed, error_msg=str(e)
```

**验收标准**：上传 20 页 PDF，状态最终 `ready`，`chunk_count > 0`，MinIO 能下载原文件；传 `.exe` 返回明确 400 错误。

---

### 模块 2：切分策略

- **目标**：把 Document 切成适合检索的 chunk。
- **输入**：`list[Document]` + `chunk_size` / `chunk_overlap`；**输出**：`list[Document]`（带 source/page metadata）。

**实现步骤**：
1. 用 `RecursiveCharacterTextSplitter`，分隔符优先级 `["\n\n", "\n", "。", "，", " "]`。
2. 参数从 kb 表读取（前端可配），做到参数化。
3. 给每块写入 metadata：`source`（文件名+页码）、`page_no`。

**关键代码**：

```python
# app/services/splitter.py
from langchain_text_splitters import RecursiveCharacterTextSplitter


def split_docs(docs, chunk_size=500, chunk_overlap=50):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", "。", "，", " "],
        length_function=len,
        add_start_index=True,
    )
    return splitter.split_documents(docs)
```

**验收标准**：每块 ≤ 500 字符，相邻块有约 50 字符重叠；改参数重建后检索结果变化（说明参数真的生效）。

---

### 模块 3：向量化与入库

- **目标**：把 chunk 编成 1024 维向量写入 pgvector，并建 chunk_meta 关联。
- **输入**：切分后的 chunks + kb_id/doc_id；**输出**：写入两张表。

**实现步骤**：
1. 批量（batch=32）调用 BGE-M3 embed，得到向量列表。
2. 逐条写 MySQL `chunk_meta` 拿自增 id。
3. 用该 id 写 pgvector `chunk_embedding`。
4. 全部成功后更新 document 状态；失败置 `failed`。

**关键代码**：

```python
# app/services/embed.py
def embed_and_store(chunks, kb_id, doc_id, db, pg_conn, embedding_model):
    texts = [c.page_content for c in chunks]
    vectors = embedding_model.embed_documents(texts)  # 批量
    for i, (c, vec) in enumerate(zip(chunks, vectors)):
        meta = ChunkMeta(
            doc_id=doc_id,
            kb_id=kb_id,
            seq=i,
            content=c.page_content,
            tokens=len(c.page_content),
            page_no=c.metadata.get("page"),
            source=f"{c.metadata.get('source')}#p{c.metadata.get('page', 1)}",
        )
        db.add(meta)
        db.flush()  # 拿 meta.id
        pg_conn.execute(
            "INSERT INTO chunk_embedding(chunk_id, embedding) VALUES (%s, %s)",
            (meta.id, vec),
        )
    db.commit()
    pg_conn.commit()
```

**验收标准**：一个 20 页 PDF 入库耗时可接受（本地模型 < 1 分钟）；用一条已知问题的向量查询能召回正确分块；向量维度 = 1024。

---

### 模块 4：检索问答与 SSE 流式输出

- **目标**：问题向量化 → Top-K 检索 → 拼 Prompt → LLM 流式生成。
- **输入**：`{kb_id, question, session_id}`；**输出**：SSE `text/event-stream`。

**实现步骤**：
1. 问题 embed → pgvector 余弦检索 Top-K=4（同时取回 chunk_meta 的 content/source）。
2. 拼 Prompt（强调"仅依据资料、无依据回答'资料中未提及'、句末标 `[n]`"）。
3. 用 LangChain `astream` 流式生成，包装成 SSE 事件推送。
4. 全程挂 Langfuse callback，记录检索与生成。

**关键代码**：

```python
# app/services/retriever.py
def retrieve(query, kb_id, top_k=4, *, pg_conn, embedding_model):
    qv = embedding_model.embed_query(query)
    return pg_conn.execute(
        """SELECT m.id, m.content, m.source,
                  1 - (e.embedding <=> %s::vector) AS score
           FROM chunk_embedding e
           JOIN chunk_meta m ON m.id = e.chunk_id
           WHERE m.kb_id = %s
           ORDER BY e.embedding <=> %s::vector
           LIMIT %s""",
        (qv, kb_id, qv, top_k),
    ).fetchall()


# app/services/generator.py
PROMPT_TEMPLATE = """仅根据以下资料回答问题。若资料中没有依据，回答"资料中未提及"。
在引用到的句子末尾用 [编号] 标注来源。

资料：
{context}

问题：{question}
"""


async def stream_answer(question, hits, llm, langfuse_callback):
    context = "\n\n".join(f"[{i + 1}] {h.content}" for i, h in enumerate(hits))
    chain = ChatPromptTemplate.from_template(PROMPT_TEMPLATE) | llm
    async for token in chain.astream(
        {"context": context, "question": question},
        config={"callbacks": [langfuse_callback]},
    ):
        yield f"data: {json.dumps({'delta': token.content})}\n\n"
    yield "data: [DONE]\n\n"
```

> **SSE 事件约定**：每个 chunk 为 `data: {"delta": "..."}\n\n`；结束发 `data: [DONE]\n\n`；错误发 `data: {"error": "..."}\n\n`。前端据此拼接与停止。

**验收标准**：前端逐字显示；首字延迟 < 3 秒；Langfuse 生成一条含检索+生成的 trace；喂一个资料外问题，回答"资料中未提及"。

---

### 模块 5：引用溯源

- **目标**：把答案里的 `[n]` 映射到命中的 chunk，前端可展开看原文。
- **输入**：答案文本 + hits 列表；**输出**：`{answer, citations: [{n, source, content, score}]}`。

**实现步骤**：
1. 后端在 SSE 结束时额外推送一个 `data: {"citations": [...]}\n\n` 事件（或问答完成后接口单独返回）。
2. 前端用正则 `\[(\d+)\]` 解析答案中的引用标号，渲染成可点击角标。
3. 点击角标展开对应来源卡片（文件名、页码、原文、相似度）。

**验收标准**：每个 `[n]` 都能高亮对应来源；人工抽检 10 条，来源确实包含答案依据的命中率 > 80%。

---

### 模块 6：评测集管理

- **目标**：手工新增 + CSV 批量导入评测用例。
- **输入**：用例字段 question / reference_answer / reference_doc_ids；**输出**：入库 eval_case。

**实现步骤**：
1. 列表接口按 dataset 分页；新增/编辑/删除接口。
2. CSV 导入：前端上传 CSV → 后端用 pandas/csv 解析 → 批量写库 → 返回成功条数与失败行。
3. 预置 100 条黄金集作为 SQL seed（README 提供导入脚本）。

**CSV 模板**（首行为表头）：
```csv
question,reference_answer,reference_doc_ids
产品保修期多久？,整机保修一年,doc_001
如何申请退款？,在订单页提交退款申请,doc_002
```

**验收标准**：新增/导入/编辑/删除都可用；导入 100 条后列表分页正常；seed 脚本一键灌入黄金集。

---

### 模块 7：评测运行与 Faithfulness 单指标

- **目标**：对数据集逐条跑问答 → Judge 打忠实度 → 落库 → 汇总。
- **输入**：`{kb_id, dataset_id, config}`；**输出**：`run_id`，异步执行，完成后可查结果。

**实现步骤**：
1. 后台任务：读全部 case → 逐条调"检索 + 生成"（非流式）。
2. 收集 `answer` + `context`（命中 chunk 正文）→ 调 Judge。
3. Judge 输出 `{score: 0|1, reason}` → 写 eval_result。
4. 全部完成 → 计算 metrics（平均分、条数、耗时分布）→ 更新 eval_run 为 done。

**关键代码**：

```python
# app/services/evaluator.py
JUDGE_PROMPT = """判断答案是否完全由给定资料支持。只输出 JSON：{{"score": 0或1, "reason": "一句理由"}}。
资料：{context}
答案：{answer}
"""

def run_eval(kb_id, dataset_id, config, db, pg_conn, llm, judge_llm, callback):
    cases = db.query(EvalCase).filter_by(dataset_id=dataset_id).all()
    scores = []
    for case in cases:
        hits = retrieve(case.question, kb_id, config["top_k"],
                        pg_conn=pg_conn, embedding_model=embedding_model)
        answer = generate_nonstream(case.question, hits, llm, callback)
        context = "\n".join(h.content for h in hits)
        judge_out = judge_llm.invoke(JUDGE_PROMPT.format(context=context, answer=answer),
                                     config={"callbacks": [callback]})
        result = parse_json(judge_out.content)   # {score, reason}
        scores.append(result["score"])
        db.add(EvalResult(run_id=run_id, case_id=case.id, question=case.question,
                          answer=answer, score=result["score"],
                          judge_reason=result["reason"]))
    db.add(EvalRun(... metrics_json={"faithfulness": mean(scores), "count": len(scores)}))
    db.commit()
```

**裁判防偏差（必须做到，面试高频追问）**：
- 裁判模型与被测模型**不同源或高一档**；
- Judge `temperature = 0`；
- 保留 20% 人工抽检校准，记录一致率；
- 最终可升级为成对比较消除位置偏差（P1）。

**验收标准**：100 条跑完得平均分与最差 10 条；改切分参数重跑分数变化可见；Judge 结果落库可追溯。

---

### 模块 8：召回调试台

- **目标**：输入问题，展示 Top-K 命中分块（内容 + 分数 + 来源），把检索黑盒透明化。
- **输入**：`{kb_id, question, top_k}`；**输出**：`[{content, score, source}]`。
- 复用模块 4 的 `retrieve()`，只是不生成答案。前端用分数条展示，降序排列。

**验收标准**：输入问题能看到 K 条分块与相似度分数，按分数降序；这是"检索没召回 vs 生成没用好"定位的起点。

---

## 8. API 接口详细定义

> 统一前缀 `/api/v1`，除登录外均需 `Authorization: Bearer &lt;token&gt;`。错误统一返回 `{"code": 400, "msg": "..."}`。

| # | 方法 | 路径 | 请求 | 响应 |
|---|---|---|---|---|
| 1 | POST | `/auth/login` | `{username,password}` | `{access_token}` |
| 2 | POST | `/kb` | `{name,description,chunk_size,chunk_overlap}` | `{id,name,...}` |
| 3 | GET | `/kb` | — | `[{id,name,doc_count}]` |
| 4 | POST | `/kb/{id}/documents` | multipart `file` | `{document_id}` |
| 5 | GET | `/documents/{id}` | — | `{status,chunk_count,error_msg}` |
| 6 | POST | `/query` | `{kb_id,question,session_id}` | SSE 流（含 citations 事件） |
| 7 | POST | `/retrieve/debug` | `{kb_id,question,top_k}` | `[{content,score,source}]` |
| 8 | POST | `/eval/datasets` | `{name,source}` | `{id}` |
| 9 | POST | `/eval/datasets/{id}/cases` | `{cases:[...]}` | `{imported,failed}` |
| 10 | POST | `/eval/datasets/{id}/cases/import` | multipart CSV | `{imported,failed_rows}` |
| 11 | GET | `/eval/datasets/{id}/cases` | `?page&size` | `{items,total}` |
| 12 | POST | `/eval/runs` | `{kb_id,dataset_id,config}` | `{run_id}` |
| 13 | GET | `/eval/runs/{id}` | — | `{status,metrics,worst_cases[]}` |
| 14 | GET | `/eval/runs` | — | `[{id,metrics,created_at}]` |

**关键接口示例**

`POST /query` 响应（SSE）：
```
data: {"delta": "根据资料"}
data: {"delta": "，保修期为一年[1]。"}
data: {"citations": [{"n":1,"source":"产品手册.pdf#p3","content":"整机保修一年","score":0.87}]}
data: [DONE]
```

`GET /eval/runs/{id}` 响应：
```json
{
  "status": "done",
  "metrics": {"faithfulness": 0.86, "count": 100, "avg_latency_ms": 2100},
  "worst_cases": [
    {"question":"...", "answer":"...", "score":0, "judge_reason":"答案含资料外内容"}
  ]
}
```

---

## 9. 前端页面设计（Vue3 + Element Plus + ECharts）

| 页面 | 路由 | 核心组件 | 关键交互 |
|---|---|---|---|
| 登录 | `/login` | el-form | 拿 token 存 localStorage |
| 知识库管理 | `/kb` | el-table + el-dialog + el-upload | 新建 KB、上传文档、看解析状态标签、配切分参数 |
| 问答 | `/chat` | 自建聊天组件 | 选 KB、SSE 流式气泡、引用角标可展开来源卡片 |
| 召回调试台 | `/debug` | 分数条卡片 | 输入问题看 Top-K 分块与分数 |
| 评测集 | `/eval/datasets` | el-table + el-upload(CSV) | 增删改查用例、CSV 导入 |
| 评测看板 | `/eval/board` | ECharts + el-table | 分数柱状图（多 run 对比）、最差 10 条明细 |

**SSE 前端读取示例**：
```js
const es = new EventSource(`/api/v1/query?...`) // 或用 fetch + ReadableStream（POST 场景）
reader.read().then(({done, value}) => {
  const text = decoder.decode(value)
  // 解析 "data: ...\n\n"，遇到 [DONE] 停止
})
```
> 因 POST 需用 fetch + `ReadableStream` 手动解析 SSE 帧（EventSource 只支持 GET），或用 `@microsoft/fetch-event-source` 库简化。

**看板图表**：
- 分数对比柱状图：X 轴 = 各次 run，Y 轴 = faithfulness 平均分，直观看到"基线 0.80 → 优化 0.9x"。
- 最差 10 条表格：question / answer / score / judge_reason，支持点击展开引用。

---

## 10. 可观测埋点设计（Langfuse）

| 埋点位置 | trace/span | 记录内容 |
|---|---|---|
| 问答请求 | trace `query` | session_id、问题、总耗时、总 token |
| 检索步骤 | span `retrieve` | top_k、命中 chunk id/score、耗时 |
| LLM 生成 | LangChain callback | prompt、completion、token、延迟、模型名 |
| 评测运行 | trace `eval_run` + 每条 case 一个 span | score、judge_reason、case_id |

**接入方式**：`langfuse.langchain.CallbackHandler()` 作为 config callbacks 传入 chain；评测时给每条 case 建 span 便于下钻。

**验收**：一次含检索的问答，在 Langfuse 能看到完整时间线与成本统计；评测 run 能按 case 展开。

---

## 11. 开发任务拆解（WBS）

| 阶段 | 任务 | 产出 | 依赖 | 参考工期 |
|---|---|---|---|---|
| W1 | 底座：FastAPI 骨架、config、DB、JWT、异常、Langfuse 单例、compose | 能登录、能访问 /docs、Langfuse 收到测试 trace | — | 3–4 天 |
| W2 | 入库：模块 1/2/3（上传解析切分向量） | 传 PDF 能 ready 且可检索 | W1 | 4–5 天 |
| W3 | 问答：模块 4/5（SSE + 引用） | 前端逐字问答 + 引用展开 | W2 | 4 天 |
| W4 | 评测：模块 6/7 + 看板 | 100 条跑出分数 + 最差 10 条 | W3 | 5 天 |
| W5 | 调试台 + 演示数据 + README | 一键演示、架构图、视频 | W4 | 3 天 |

> 时间有限时优先保证 W1–W4（项目一完整可用）。

---

## 12. 测试与验收方案

### 12.1 平台自身测试（用 pytest 测平台）

| 层级 | 测试对象 | 用例示例 |
|---|---|---|
| 单元 | splitter / Judge 解析 | 切分重叠正确；Judge JSON 解析容错 |
| 接口 | 各 API | 上传非法格式返回 400；分页正确 |
| 集成 | 入库→检索闭环 | 上传后能检索到已知内容 |

### 12.2 端到端验收清单（Definition of Done 复述）

- [ ] compose 一键起服务，前端可访问
- [ ] 上传 PDF → ready → chunk_count>0
- [ ] SSE 流式问答 + 引用可展开
- [ ] 100 条评测出分数 + 最差 10 条
- [ ] 改参数重跑分数变化可见
- [ ] Langfuse 有 trace
- [ ] README 含架构图/命令/截图/真实分数

---

## 13. 功能分级清单（P0/P1/P2）

| 模块 | P0（本期） | P1（增强） | P2（深层） |
|---|---|---|---|
| 解析 | PDF/TXT/MD | Word/Excel | 扫描件 OCR |
| 切分 | 递归切分+参数可配 | 父子分块、语义切分 | 结构化切分 |
| 检索 | 向量单路 Top-K | BM25+向量 RRF、Rerank | 查询改写(多查询/HyDE/指代消解) |
| 生成 | SSE + 引用溯源 | 多轮对话记忆 | Agentic RAG(LangGraph 自主检索-评估-改写-自查) |
| 评测集 | 手工 + CSV | 文档自动生成、点踩沉淀 badcase | 合成集、难例挖掘 |
| 指标 | Faithfulness 单指标 | RAGAS 五指标、L0–L5 分层归因 | 多维正确性、人工评审流 |
| 门禁 | 分数看板+最差用例 | 基线/阈值三档门禁 + GitHub Actions | 自动阻断合入、趋势告警 |
| 观测 | 单次 trace | 会话级 trace + 成本统计 | 报告与 trace 联动下钻 |

---

## 14. 风险与规避

| 风险 | 表现 | 规避 |
|---|---|---|
| 召回质量差 | 答非所问、漏召回 | 用调试台定位是检索还是生成；调 chunk_size/top_k/Prompt 三板斧；P1 上 Rerank |
| Judge 自我偏袒 | 分数虚高 | 不同源/高一档模型、temp=0、20% 人工抽检、成对比较 |
| 向量元信息不一致 | 检索结果对不上来源 | 固定写顺序、失败重建、切模型全量重建、配置锁模型名 |
| SSE 中断 | 前端卡住 | 前端超时与重连、`[DONE]` 与 error 事件、后端 try/finally 关闭 |
| 成本失控 | 评测批量跑烧钱 | 开发期用兼容 API、限制并发与 max_tokens、Langfuse 统计成本 |
| 解析大文件慢 | 上传后久久不 ready | 后台任务 + 状态轮询、限制文件大小、进度提示 |

---

## 15. 附录

### 15.1 关键配置速查

- Top-K = 4；chunk_size = 500；chunk_overlap = 50；embedding_dim = 1024；Judge temperature = 0。
- 所有 key 只在 `.env`，`.env.example` 提供模板，`.gitignore` 忽略 `.env`。

### 15.2 演示数据准备清单

1. 3 个知识库：产品手册 / 售后 FAQ / 规章制度（各 5–20 页 PDF）。
2. 100 条黄金评测集（CSV，含 question/reference_answer）。
3. 一次"基线 run"与一次"优化 run"的分数截图（0.80 → 0.9x）。

### 15.3 面试追问速答

- **裁判偏差**：见模块 7 四条防偏差措施。
- **检索没召回还是生成没用好**：用召回调试台看有没有命中正确 chunk；P1 用 L0–L5 分层归因。
- **为什么不用 Milvus**：P0 规模 pgvector 够用、少一个中间件；P1 千万级再评估。


