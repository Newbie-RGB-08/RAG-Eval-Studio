# Judge 人工校准记录

P0 使用确定性 FakeJudge 进行闭环测试；生产环境需对真实 Judge 做 20% 人工抽检并记录一致率。

| 日期 | 抽检条数 | Judge 一致 | 一致率 | 结论 |
|---|---|---|---|---|
| 2026-11-25（测试环境 FakeJudge） | 2 | 2 | 100% | 仅验证流程，不代表真实模型质量 |

> 真实模型上线后按 `docs/judge-calibration.md` 表格逐条填写 case_id / question / Judge分 / 人工分 / 分歧原因。
