# ZQ-Trade 工程重构路线图

更新：2026-12-12，Milestone 6。当前封存评级版本仍为 `e8376b032a7d`。
关联既有变更：[unify-gt-structure-rating](../openspec/changes/unify-gt-structure-rating/)。
本轮只新增只读诊断、离线工程检查及文档；不改六维口径、不写人工复核、不重启或切换线上评级。

## Overnight Completed Milestones

| 提交 | 已完成内容 |
| --- | --- |
| `5ee1a7a4` | 建立重构前干净代码基线 |
| `3d3b899b` | 配置路径校验、文档与规则收敛、既有测试修复 |
| `d77d904e` | P3：运行态清理与 8000 服务控制脚本、隔离测试 |
| `d93c209c` | P1-A：以注册表替换 gt_rating / gt_rating_basis 特例分支链 |
| `02651a08` | P2：测试及脚本盘点、扩展测试入口、退役脚本归档 |
| `9c7dfa96` | P0 Phase 1：追踪封存运行闭包，提供逐字段评级对照工具 |
| `a84c9520` | P0 Phase 2：core.rating_engine 对齐 e8376b032a7d，提供并行对照能力 |
| Milestone 6（本次工作区，尚未提交） | Morning Brief：53 条存疑只读简报、静态架构检查器、离线合成契约测试及路线图同步 |

## 当前状态与验收边界

| 阶段 | 状态 | 交付及边界 |
| --- | --- | --- |
| P0 Phase 1 | **DONE** | 闭包追踪与黄金对照工具；[闭包报告](P0_RATING_ENGINE_CLOSURE.md) 是当次观察证据，不是所有分支静态完备证明 |
| P0 Phase 2 | **DONE** | 仓库内配置、manifest、pipeline 与 DL 适配模块；入口对齐当前封存版本；外部受封存依赖仍保留 |
| P1-A | **DONE** | gt_rating / gt_rating_basis 使用能力注册表派发，保留既有回放契约 |
| P2 | **DONE** | [测试与脚本盘点](TEST_AND_SCRIPT_INVENTORY.md)、scripts/test_extended.py、scripts/legacy/；历史失败与外部依赖仍按盘点单列，DONE 不代表全部旧测试通过 |
| P3 | **DONE** | scripts/cleanup_runtime.py 支持 dry-run 与引用保护；scripts/service_ctl.py 规范服务环境及显式重启；本轮未执行清理 |
| Morning Brief / Milestone 6 | **DONE** | [GT 53 存疑简报](GT_53_DOUBTFUL_BRIEF.md)，系统 / human_json / labels 独立列；scripts/check_architecture.py；新增合成测试纳入 scripts/test.py |

Morning Brief 本次快照：53 条（cn 31、us 22、hk 0；做多 39、做空 14）。
优先口径决策 9 条（PT=C、LK 系统 B/C 对人工不适用）；已填项追平 4 条；纯文字备注 6 条；未填且无备注 0 条；其余分歧 34 条。
“追平”只比较人工已填项，不自动将部分标注认定为完整六维，不自动核销存疑。

## P0：评级运行链收拢

Phase 1 与 Phase 2 已完成。旧版路线图中的评级入口已由 `a84c9520` 对齐。
Phase 3 已迁入评级运行闭包与模型，并完成行情依赖解耦。候选为
`ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`，由仓库内
`release_manifest.json` 的字节 SHA 标识，`active_release.json` 记录版本指针。
库切换、回退和回退后的初始化在 SQLite 一致性副本上通过。生产视图、8000 重启、
浏览器回读和发布回退窗口仍待单独授权。

- 旧发布 `e8376b032a7d` 的评级与四批测试回执作为回退证据保留。
- 迁移在同一事务内复算 243 条冻结输入与入口摘要，核对已验收投影后切换视图。回退后初始化保留旧绑定。
- 四批测试集逐批校验成员、输入和回执，再按候选、`e8376b032a7d`、TY、SF、LK 顺序选版。
- 最终重封版本启用外部路径阻断，与 `e8376b032a7d` 对照，336/336 原生回执、243/243 入库投影、8/8 详情取证零差异，命令退出 0。明细为 `/tmp/zq_phase3_parity_336_final.json`。
- 异地验签、架构检查及 600820 两个 Worker 均退出 0。路径审计越界 0 次。
- GT 入库、异地运行和发布门禁见 [Phase 3 验证记录](../openspec/changes/p0-phase3-vendor-reseal/verification.md)。

## P1：派发与服务目录

**P1-A DONE**：注册表派发已落地。
**P1-B 待下次计划重构发布**：将 web/services/ 按 GT、扫描、行情、研究、交付逐步分包，
过渡期提供 re-export，验证导入契约和回放行为；涉及封存文件的调整与重封同步发布。

## P2：脚本与测试资产

**DONE**：核心隔离入口与扩展入口职责明确，历史阶段脚本有归档清单。
新增有效快跑契约继续纳入 scripts/test.py；外部依赖、历史失败与慢测试依盘点清单单独治理。
本次核心入口共 23 套，新增 test_gt_doubtful_brief.py 使用合成 SQLite 库，不连接生产库。

## P3：运行态治理

**DONE**：清理器与服务控制工具已具备。后续运行维护应先 dry-run，再按数据库引用保护执行；
部署与重启使用受控服务入口。工具已完成不等于已安排周期任务或已执行生产清理。

## 下一次发布的依赖方向收尾

`core/` 不得新增任何 `web` / `web.*` 导入。当前仅 `core/data/fetcher.py` 是静态检查器显式记录的
封存遗留例外；其解耦与 P0 Phase 3 同次重构发布处理，移除例外前先迁出对 web 层的依赖并验证行情契约。
`core/rating_engine/` 没有此例外。

本轮写入边界：禁止写入 data/zqtrade.db、Work 目录、release.json 及其所有封存文件，
包含既有漂移项 web/config.py 与 web/services/gt_holdout.py。本轮不修正这些既有漂移。
导出器使用 mode=ro 与 query_only 双重只读约束，合成测试验证写入被拒绝。
现场核对中数据库主文件哈希发生变化且 WAL 消失；再次只读查询生成的 53 条简报完全一致。
未确定该物理文件变化来源，不将其报告为数据库文件前后哈希一致。

## Milestone 6 可复算验收

```sh
venv/bin/python tests/test_gt_doubtful_brief.py
venv/bin/python scripts/export_gt_doubtful_brief.py --output docs/GT_53_DOUBTFUL_BRIEF.md
venv/bin/python scripts/check_architecture.py --check-bundle --json
venv/bin/python scripts/test.py
openspec validate --all --strict
```

架构检查覆盖全 core 的依赖方向、core/web/scripts 临时目录编译、指定入口的用户绝对路径、
.gitignore 必需规则；可选 bundle 审计必须零 unexpected_mismatch、零 missing、全部 patch_checks 为 ok。
封存基线共 1648 项：1646 项匹配，2 项为原有非评级漂移；要求本次零新增漂移。

本次实测：新增 5 项合成契约测试通过；23 套核心隔离测试全部通过；OpenSpec 严格检查 3 项通过；
726 个 Python 文件编译通过；19 项补丁校验全部 ok；53 条唯一明细链接与全部表格列宽核对通过。
Git 工作区仅包含本任务指定的 6 个文件；封存清单与 1648 项依赖审计状态相对执行前零新增漂移。
