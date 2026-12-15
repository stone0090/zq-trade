# M1-C 验收记录 · 2026-12-14

分支 `codex/v2-ai-labels`，起点 `9984be91`。只读 GET 确认 8000 健康状态正常、看板活动评级版本 `ac2ef26f108e`。未运行真实事件标注、模型、线上迁移、服务重启或通知，未修改任何真实评级或样本。交付范围为机制与试点设计。

## 复验

从本工作树顶层执行。解释器复用主仓虚拟环境，已核实服务模块从本工作树加载。独立测试不在现有 scripts/test.py 固定清单内，须分别运行。

```sh
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
export ZQ_SCHEDULER_ENABLED=0 ZQ_IMPORT_LABELED_CASES=0
export ZQ_PLAN_RESEARCH_ENABLED=0 ZQ_HOLDING_RESEARCH_ENABLED=0
PY=/Users/stone/Code/github/stone0090/zq-trade/venv/bin/python
"$PY" -m unittest -v tests.test_gt_ai_labels
"$PY" scripts/test.py
OPENSPEC_TELEMETRY=0 openspec validate --all --strict
```

| 检查 | 结果 |
|---|---|
| 独立内存库 | 16/16 通过。重复迁移与事务回滚、双版本隔离、重试、防覆盖含 REPLACE、历史 AI 和人工原评不变、缺证与只读选择。港股日历依赖出现 NumPy 弃用警告。 |
| 盲包与入口 | 三根合成小时线取 K2，修改 K3 并重算完整摘要后盲包相同，旧入口写回被拒。禁止 SELECT 答案表仍能生成。验证训练资格、留出 ID 和摘要、A/H/美股时段、非小时拒绝、准备输入及历史中美标签转换。 |
| B 的合成调用 | [示例](interface.md) 分别在内存库及工作树内临时新库执行成功。后者用 web.database.init_db 初始化真实表结构，由 snapshot_from_connection 构造合成入口。校验外键和库完整性，关闭后以 mode=ro 重开，回读结果一致。 |
| 现有离线回归 | 25 组通过，unittest 汇总 285 条。禁用调度，测试脚本隔离数据并阻断网络。 |
| OpenSpec | 全部严格检查 9/9 通过。 |

## 交接

集成会话负责接入增量迁移和权限，核对完整留出清单、版本配置与材料摘要，确认 GET 无写入并复验历史不变。主库接线和上线前按统一流程全套回归及页面回读。服务只检查证据结构与 K 号范围，不能代替人工复算或证明模型实际使用的模板。未测真实标注质量或准确率。十例尚未抽取，执行前遵循 [试点方案](pilot.md) 的入库和 8000 回读要求。
