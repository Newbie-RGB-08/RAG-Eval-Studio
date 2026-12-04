# 已知问题

| 编号 | 现象 | 原因 | 临时方案 | P1 归属 |
|---|---|---|---|---|
| G4 | reload 时文档状态卡 parsing | BackgroundTasks 随进程重启丢失 | 启动时超时自愈置 failed + 重建向量（2026-11-25 已在容器复验通过） | 换 Celery |
| S2 | Judge 可能存在自我偏袒 | 同源模型风险 | 不同源/高一档 + temp=0 + 20% 人工校准 | 成对比较消除位置偏差 |
| P1-1 | 未接入 RAGAS 五指标与 L0–L5 分层归因 | P0 范围控制 | 当前只用 Faithfulness | 按 PRD 13 节扩展 |
| P1-2 | 接口无速率限制 | P0 未实现 | 内网演示使用 | 网关层限流 |
| P1-3 | 真实 LLM/Judge/Langfuse 未配置 key | 本地无可用 key | 验证到"无 key 优雅报错"边界；其余链路容器已复验 | 配置 key 后跑 Judge 人工校准与 trace 上报 |
| P1-4 | MinIO 官方镜像链路待复验 | 本机加速器 `dc.j8.work` 521 + MinIO 对第三方镜像分发限制（daocloud/quay/各高校源 403/401），直连 docker.io、dl.minio.org 不可达 | 用 `docker-compose.s3lite.yml` 覆盖为 S3 协议兼容的 s3rver（同协议真实落盘，已 12/12 验证） | 网络恢复后用主 `docker-compose.yml` 复验官方 minio/minio + mc |

## 容器链路复验状态（2026-11-25）

上一轮结论"本机 Docker daemon 未运行，生产容器链路需在有 Docker 的环境复验"**已闭环**：

- Docker Desktop 重启后引擎恢复（29.2.1），完整 compose 栈拉起成功；MySQL/pgvector/对象存储/API/Langfuse 容器均运行。
- `scripts/verify_containers.py` 12/12 PASS；`down`（保留卷）与 `down -v && up -d`（全新）均幂等；中断自愈与重建向量在真实存储上验证通过。详见 `docs/test-report.md`。
- 复验中发现并已修复 7 个此前被测试适配层掩盖的生产问题（跨库 JOIN、bucket 未初始化、迁移未编排、init 脚本分词、alembic 依赖/sys.path、默认账号缺失、3306 端口冲突），全部清单见 test-report 末章。

## 页面交互复验与修复（2026-11-26）

为「启动后在页面上真正完成交互」做了一轮端到端复验，暴露并修复了 10 个此前未被 API 层测试覆盖的问题，详见 `docs/启动与页面交互执行手册.md` §8。要点：

| 问题 | 状态 |
|---|---|
| 无 API key 时问答只报错、评测全 failed、看板 0 分 | 新增 `LLM_MODE` / `JUDGE_MODE`（默认 `api`，不改生产行为），`fake` 走确定性 FakeLLM；演示实测 0.38 / 0.38 |
| 看板详情 `GET /eval/runs/{id}` 在 MySQL 报 500（`NULLS LAST` 不支持） | 改 `CASE` 排序；新增跨 MySQL/PG/SQLite 编译回归测试 |
| 上传后页面看不到解析状态、doc_count 不刷新 | 新增文档列表接口 + KB 页状态轮询与重建按钮 |
| 前端走 vite proxy 时 `/api` 被 SPA fallback 吞成 HTML | 前端显式直连 `http://localhost:8000` + 后端 `CORS_ORIGINS` 配置化 |
| `down -v` 后 MySQL 初始化竞态导致 api 连不上库退出 | api 启动等待真实连接 + 更严格 healthcheck + `restart: unless-stopped`；全新拉起 4 秒就绪 |
| 看板不刷新、评测集固定取第一个 KB、无路由守卫 | 前端逐页补齐 |

复验结果：`verify_ui_chain.py` **18/18**、`verify_containers.py` **12/12**、`pytest tests` **31 passed**、覆盖率 **81.85%**（门禁 70%）、ruff 全绿、`npm run build` 成功。

> 补充：`LLM_MODE=fake` 的答案是确定性资料抽取，仅用于验证工程链路；真实模型效果评估仍需切回 `api` 模式并配置 key。

## 使用注意

- 受限网络启动方式：`docker compose -f docker-compose.yml -f docker-compose.s3lite.yml up -d`。s3rver 凭证固定 `S3RVER/S3RVER`，override 中已为 api 覆盖；该镜像 tag 曾占用本地 `minio/minio:latest`，若后续拉到官方镜像需重新 tag。
- 默认管理员 `admin/admin123` 由 `app/tasks/bootstrap.py` 幂等创建，生产用 `DEFAULT_ADMIN_PASSWORD` 覆盖。
- 本机 3306 被已装 MySQL 占用，compose 宿主映射为 3307（容器网络内仍 3306）。
