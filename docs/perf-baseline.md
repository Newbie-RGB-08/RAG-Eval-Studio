# 性能基线（实测数据）

环境：Windows / Python 3.12 / SQLite 测试库 / 内存向量库 / FakeLLM（确定性）
说明：生产环境使用 MySQL + pgvector + 真实 LLM 时数据会不同，需在部署环境复测。

| 用例 | 指标 | 实测 | 计划阈值 | 结论 |
|---|---|---|---|---|
| T3-P1 问答延迟 | p50 / max（10 次，端到端含 SSE 帧解析） | 1.95ms / 4.16ms | P95 < 3000ms | PASS（FakeLLM 环境） |
| T2-P1 入库 | 20 页 PDF 资产已生成 | 12KB / 20 页 | 本地 embed < 60s | 待生产环境复测 |
| T4-P1 评测 | 100 条 run ×2（FakeLLM） | 基线 0.38 / 优化 0.38（chunk 500→80, top_k 4→6） | 分数变化可见 | 如实记录：本演示资料仅 3 句，切分参数变化不改变检索命中；strategy_json 正确区分两次实验，看板可对比。真实 LLM 场景需在更长的 20 页文档上复测 |

命令：`py -3.12 tests/perf/bench_query.py`
