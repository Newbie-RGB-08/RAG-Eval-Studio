# RAG-Eval Studio（P0）

企业级知识库问答 + 自评测平台。上传 PDF/TXT/MD → 向量检索 → SSE 流式问答（带引用）→ Faithfulness 评测 → 看板对比。

## 启动

> **完整的分步启动与页面交互操作见 `docs/启动与页面交互执行手册.md`**（含三种运行模式、逐页操作步骤、故障排查表）。

零 API Key 的离线演示模式（推荐首次，页面全部功能可交互）：把 `.env` 中 `LLM_MODE` / `JUDGE_MODE` / `EMBEDDING_MODE` 都设为 `fake`；真实模型模式改为 `api` 并填写 key。修改 `.env` 后必须 `docker compose up -d --force-recreate api`（`restart` 不会重读 `env_file`）。

```bash
cp .env.example .env       # 按上面的说明设置三个 MODE
docker compose up -d       # 一键拉起 MySQL / Redis / MinIO / pgvector / Langfuse / API
# 本机镜像加速器拉不到 minio/minio 时改用：
# docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d
```

启动后**轮询 `http://localhost:8000/health` 直到返回 `{"status":"ok",...}`**（首次初始化时间不固定，不要固定 sleep），再执行：

```bash
py -3.12 scripts/seed_demo_http.py     # 一键灌入 4 个知识库 + 100 条用例 + 2 次真实评测
cd frontend && npm install && npm run dev   # http://localhost:5173，账号 admin / admin123
py -3.12 scripts/verify_ui_chain.py        # 页面链路 18 项验收
```

启动自动完成三件事（无需手工命令）：`alembic upgrade head` 建表 → pgvector 扩展/HNSW 索引 + MinIO bucket 初始化 → 幂等创建默认管理员。

- API：`http://localhost:8000/docs`；Langfuse：`http://localhost:3000`
- MySQL 宿主调试端口为 **3307**（容器网络内仍是 `mysql:3306`，避开本机已装 MySQL 的 3306）
- 默认账号 `admin / admin123`，生产用环境变量 `DEFAULT_ADMIN_PASSWORD` 覆盖并首次登录后修改

链路验证（容器全部起来后一键跑完 12 项断言）：

```bash
py -3.12 scripts/verify_containers.py
```

> 受限网络说明：若本机加速器无法拉取 `minio/minio` 官方镜像（MinIO 对镜像分发有限制），可用 S3 协议兼容的验证编排复验对象存储链路：
> `docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d`
> 主编排文件仍以官方 MinIO 为准，网络恢复后直接用主文件复验即可。详见 `docs/known-issues.md`。
>
> 无 Docker 守护进程时可用 SQLite + 内存向量库 + FakeLLM 运行完整测试（见下）。

前端：

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173
```

## 测试

```bash
py -3.12 -m pip install -r requirements-dev.txt
py -3.12 -m pytest tests/unit tests/api tests/integration -q
py -3.12 tests/perf/bench_query.py
```

## 架构

```
Vue3 前端 → FastAPI API → services(ingest/splitter/embed/retriever/generator/evaluator)
                       → MySQL(元数据) + pgvector(向量) + MinIO(文件) + Langfuse(trace)
```

## 已知问题（P1 归属）

- 开发模式 `uvicorn --reload` 会中断正在执行的 BackgroundTasks；启动时自愈会把超时 parsing 文档置 failed，可点击"重建向量"恢复。P1 换 Celery。
- Judge 人工抽检校准流程见 `docs/judge-calibration.md`；P1 增加多指标与成对比较。
- 默认容器凭据仅用于本地演示，生产部署前必须修改。

## 文档

- 技术方案：`docs/RAG-Eval Studio 技术方案PRD.md`
- **启动与页面交互手册：`docs/启动与页面交互执行手册.md`**
- 校验与测试计划：`docs/执行计划校验与测试计划.md`
- 逐日执行计划：`docs/详细开发与测试执行计划.md`
- 测试记录：`docs/test-report.md`；性能数据：`docs/perf-baseline.md`；错误码：`docs/error-codes.md`
