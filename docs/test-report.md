# 测试执行记录

环境：Windows / Python 3.12 / SQLite（测试）+ 内存向量库 + FakeLLM（确定性）｜日期：2026-11-25
补充环境：Docker Desktop 29.2.1 / WSL2 / compose v5.0.2（生产容器链路复验，见末章）

## W1 底座

| 用例 | 结果 | 证据 |
|---|---|---|
| T1-F1 登录 | PASS | `tests/api/test_auth.py::test_login` |
| T1-F2 鉴权三态 | PASS | `test_protected_routes` |
| T1-F3 bcrypt | PASS | `test_password_hashed` |
| T1-F4/F5 配置 | PASS | `tests/unit/test_config.py` |
| T1-M1 lint | PASS | ruff check 全绿 |
| T1-M2 迁移 | PASS | `alembic/versions/0001_initial.py`；容器复验 MySQL 9 表 + `alembic_version=0001_initial` |

## W2 入库

| 用例 | 结果 | 证据 |
|---|---|---|
| T2-F1 三格式解析 | PASS（TXT/PDF） | test_upload_txt_and_status + 20页PDF资产 |
| T2-F2 非法文件 | PASS | test_reject_illegal_files（4001/4002） |
| T2-F3 状态机 | PASS | 同上 |
| T2-F4 切分参数 | PASS | test_chunk_size_and_overlap |
| T2-S1 文件名清洗 | PASS | test_filename_sanitization + test_path_traversal_filename |
| T2-S3 伪造后缀 | PASS | test_sniff_suffix + test_reject_illegal_files |
| T2-D1 双库一致性 | PASS | test_double_store_consistency（故障注入回滚） |
| T2-D2 维度校验 | PASS | test_dimension_validation |

## W3 问答

| 用例 | 结果 | 证据 |
|---|---|---|
| T3-F1 SSE 流 | PASS | test_sse_stream_and_citations |
| T3-F2 资料外拒答 | PASS | test_out_of_scope_question |
| T3-F3 引用溯源 | PASS | citations 事件断言 |
| T3-F4 空 KB | PASS | test_empty_kb |
| T5-F2 检索一致性 | PASS | test_debug_uses_same_retrieve |
| T3-O1 trace | PASS | tracer spans 断言 |

## W4 评测

| 用例 | 结果 | 证据 |
|---|---|---|
| T4-F1 CSV 导入分页 | PASS | test_csv_import_and_pagination（含 GBK） |
| T4-F2 run 流程 | PASS | test_run_flow_and_board |
| T4-F3 看板数据 | PASS | 同上 |
| T4-F4 strategy 记录 | PASS | test_strategy_recorded |
| T4-D1 Judge 解析 | PASS | test_parse_valid / invalid |
| T4-D2 可复现性 | PASS | test_judge_reproducibility |
| T4-R1 run 中断恢复 | PASS | test_run_recovery |

## W5 演示与全量验收（2026-11-25）

| 项 | 结果 | 证据 |
|---|---|---|
| 全量 lint | PASS | ruff check + format --check 全绿 |
| 全量测试 | PASS | `pytest tests -q` 28  passed |
| 覆盖率门禁 | PASS | core/services 81.53% ≥ 70% |
| 前端构建 | PASS | `npm run build` ✓ built |
| 演示数据 seed | PASS | `scripts/seed_demo.py`：4 KB + 100 条黄金集 |
| 基线/优化 run | PASS（如实） | `scripts/run_baseline.py`：两次 100 条均 done，faithfulness 0.38/0.38，strategy_json 区分参数 |

## 修复记录（测试失败 → 定位 → 修复 → 通过）

1. `safe_filename` 未折叠连续点 → 加 `\.{2,}` 折叠 → PASS
2. 业务码 4001/4004 被当 HTTP 状态码 → 异常处理器映射合法 HTTP 状态 → PASS
3. FakeLLM 单字符匹配误命中资料外问题 → 改为 2 字词组且需 ≥2 命中 → PASS
4. 伪造 PDF 未前置拒绝 → 强制校验 PDF 文件头 → PASS
5. 双库一致性测试前置状态污染 → 注入故障前清理上次数据 → PASS

## 生产容器链路复验（2026-11-25 补充，Docker daemon 已就绪）

目标：消除上一轮结论中"本机 Docker daemon 未运行，生产容器链路需复验"的遗留项。
命令：`docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d` →
`py -3.12 scripts/verify_containers.py`（可复跑，12 项独立断言，非零退出码表示失败）。

### 端到端验证结果：12/12 PASS（全新 `down -v && up -d` 后复跑同样 12/12）

| 检查项 | 结果 | 证据 |
|---|---|---|
| API /health | PASS | `{"status":"ok","langfuse":false}`（无 key 优雅降级） |
| 登录（MySQL 真实账号 + JWT） | PASS | 默认账号由 `app/tasks/bootstrap.py` 幂等创建 |
| 创建知识库 | PASS | HTTP 201，MySQL kb 表 |
| 上传文档 → 对象存储真实落盘 | PASS | minio 卷内 `kb_1/xxx_容器验证.txt._S3rver_object` |
| 后台解析（无 --reload） | PASS | status=ready，chunk_count=1 |
| MySQL chunk_meta 真实写入 | PASS | 直查 `SELECT COUNT(*)` |
| pgvector chunk_embedding 真实写入（含 kb_id） | PASS | 直查 + HNSW 余弦索引 |
| 真实 pgvector 检索 | PASS | `/retrieve/debug` 返回命中，top_score≈0.2773 |
| SSE 问答流容错 | PASS | 无 LLM key 时返回 `{"error":"LLM_API_KEY 未配置"}` + `[DONE]`，HTTP 不断开 |
| 评测用例导入 | PASS | `{"imported":1,"failed":0}` |
| 评测 run 真实落库 | PASS | `run_id=1`，MySQL eval_run 表 |

### 幂等 / 一键拉起（DoD 第 1 条）

- `down`（保留卷）→ `up -d`：数据完全保留（kb/doc/chunk/run/vec 行数不变），init SQL 幂等（已存在索引输出 NOTICE skipping），API 恢复健康。
- `down -v && up -d`：全新环境自动完成 9 张表 + `alembic_version=0001_initial` + 1 个默认账号 + pgvector 扩展/表/索引 + bucket，随后完整链路 12/12 再跑一遍全绿。

### 中断恢复（G3/G4）容器复验

- 注入僵尸状态：document=`parsing`、eval_run=`running`（updated_at 回拨 30 分钟）→ 重启 api 触发 lifespan 自愈 → 两者均置 `failed` 并给出"请重新运行/重建向量"提示。
- 恢复路径：调用 `POST /api/v1/documents/1/rebuild` → `{"status":"ready","chunk_count":1}`，MySQL chunk_meta 与 pgvector chunk_embedding 同步恢复为 1 条。

### 本次复验发现并修复的真实问题（测试适配层此前掩盖，均已修复并通过验证）

| # | 问题 | 修复 |
|---|---|---|
| 1 | `PgVectorStore.search` JOIN MySQL 侧 `chunk_meta`（跨库不可 JOIN），且 `add()` 收到 kb_id 未写入 | 向量表增加 `kb_id` 列 + 索引，检索按 `e.kb_id` 过滤（`app/services/vector_store.py`、`scripts/init_vector.sql`） |
| 2 | MinIO bucket 初始化脚本未编排进 compose，首次上传必失败 | 新增 `init-minio` 服务，api `depends_on: service_completed_successfully` |
| 3 | api 容器直接起 uvicorn，未跑 alembic 迁移，MySQL 无表；且 `--reload` 会杀死后台任务 | 启动命令改为 `alembic upgrade head && python -m app.tasks.bootstrap && uvicorn ...`（去掉 --reload） |
| 4 | compose 的 init 多行 shell 脚本用字符串形式 command 被分词切碎 | 改为列表形式单参数 |
| 5 | 生产镜像缺 alembic 依赖；alembic 找不到 `app` 包 | requirements.txt 增加 alembic；`alembic.ini` 增加 `prepend_sys_path = .` |
| 6 | 迁移只建表，默认账号缺失导致"一键拉起"后无法登录 | 新增幂等 `app/tasks/bootstrap.py` |
| 7 | MySQL 宿主 3306 与本机已装 MySQL 冲突 | 宿主映射改 3307（容器内仍 3306） |

### 环境限制（如实说明）

- Docker Desktop 重启前引擎卡死约 50 分钟（init 控制接口无响应、`_ping` HTTP 500），重启后恢复为 29.2.1。
- 本机镜像加速器 `dc.j8.work` 返回 521，且 MinIO 官方镜像在 daocloud/quay/各高校源均被限制（403/401/521），直连 docker.io、quay.io、dl.minio.org 均不可达。故本次对象存储使用 `docker-compose.s3lite.yml` 覆盖为 S3 协议兼容的 s3rver（同协议、真实落盘），并覆盖客户端凭证为 s3rver 内置值。**主编排 `docker-compose.yml` 仍使用官方 minio/minio，网络恢复后需用主文件复验一次 MinIO 官方镜像**。
- LLM/Judge 未配置真实 API key，验证到"无 key 优雅报错"边界；真实模型生成与 Judge 打分、Langfuse 上报需配置 key 后复测。
- Langfuse 容器已拉起（无 key 时应用不连接，`/health` 返回 langfuse=false）。

### 复验后回归门禁

| 项 | 结果 |
|---|---|
| `pytest tests -q` | 28 passed |
| core/services 覆盖率 | 81.53% ≥ 70% |
| `ruff check` + `ruff format --check` | 全绿 |
