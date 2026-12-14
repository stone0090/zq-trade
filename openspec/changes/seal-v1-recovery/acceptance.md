# M0 · V1 封存和隔离恢复

## 范围

只验证现存的 V1 冻结数据、系统回执和参考历史。未调用评级 worker，未移动标签或切换服务。双路页面自检由对照页集成时执行。恢复结果仅供离线核对，不能用来覆盖生产新写入的复核。

- 标签 `zq-v1-baseline-20261214`，提交 `1b102c17faa942ba3258075f3d2ead5c351e3390`，源码树 `88fa4c282a9649c78e77b4d740dfa398b971b52c`。
- 正式版本 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。本次工作树基于 `9984be91`，评级代码与标签一致。严格核验发布清单 876 项，无允许漂移。Python 3.12.14，与锁文件的 88 个依赖版本逐项匹配。
- 原有 `p0-phase3-vendor-reseal` 备份库绑定相同版本，但只含 332 条人工复核，且缺本次文件式回执集，未覆盖或改写它。

## 复现

在本变更的提交上执行。若集成后 core 或 web 已变化，应在含本变更、运行代码仍匹配标签的独立检出中核验。源码标签自身早于恢复工具。命令依赖本地 Git 标签、仓库及锁定环境。不要把副本连接运行中的服务，库中保留了原来的绝对路径、任务、配置和发件箱。

```sh
P=/Users/stone/Code/github/stone0090/zq-trade
PY="$P/venv/bin/python"
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 ZQ_SCHEDULER_ENABLED=0 ZQ_IMPORT_LABELED_CASES=0
B="$P/data/backups/v1-baseline-20261214"
SHA=38e1f93b13f8480a9ea09cdbb2cd690b4f0b81d579c5b9ec12033c0aa42dae30
# 本次只执行一次，已有快照请跳过此行。新封存必须另取目录名。
"$PY" -m scripts.v1_recovery create "$P/data" "$B"
# 用上方独立记录的清单 SHA，恢复到全新目录。目标若存在须改用其他新路径。
"$PY" -m scripts.v1_recovery restore "$B" "$B-restore" --sha256 "$SHA"
```

工具仅通过 SQLite 只读连接和 online backup 复制主库。CSV 由副本重新导出。外部封签按文件名和内容重算，复制前后核对外部文件清单。正式回执严格匹配完整版本，缺失时拒绝借用旧版。没有跨数据库和文件系统的全局事务。

`manifest.json` 的 `files` 记录实际字节的 SHA-256。`business.sqlite` 与 `business.holdout` 各自对有序样本清单计算 SHA-256，逐例保留样本 ID、批次、冻结截止、输入及入口摘要、入口 K 序号、收线、方向、预测及完整结果摘要。结构化摘要使用紧凑 UTF-8 JSON、键排序和禁止非有限数。历史表按全行摘要排序后再次取摘要，保留重复行。恢复校验清单锚点、文件内容、SQLite quick_check 和外键、标签环境及重新读取的业务摘要。

## 参考来源和缺失项

- 主库 `labels` 是历史 AI 参考，最后写入 12 月 10 日。模型、提示和 Skill 版本缺乏逐例可验记录，均视为未知。保留原始修订，不能将其当成 12 月 12 日后的新版标注。
- 人工复核来自 `gt_annotation_reviews`，独立于 labels 和系统评分。另存上下文、截止和时间修订摘要。缺入口的人工意见不补填当前系统入口。
- 测试集参考来自四批 `catalog.json`，其中 60 条含独立来源字段，33 条仅能追到批次。按原始 grades 非空字段统计，80 条六维齐全，8 条四维、2 条一维、3 条无等级。模板 `gt_test_six_review_v3.jinja` 的 20 个 ID 与本批无交集。未发现单独的测试集修订库，若后续出现，当前工具拒绝忽略它。
- 通用备份命令要求所有图表位于同一根目录，实际有 50 个 GT 路径指向历史归档。这里复用其摘要与核验函数，另行复制 93 张封签 PNG。主库 243 条有 229 条图表路径、14 条为空。未迁移主库图表、独立展示缓存、外部教师材料原件或旧版文件式回执。数据库中的引用保持原状。测试集正式冻结输入取自对应发行版的 presentation-inputs。
- 备份及演练副本在同一台机器，没有异地冗余。目录权限 0700，库、清单和 CSV 均不入 Git。日志及业务配置只随整库保留，不能对外分发。

## 2026-12-14 实测

22:43（上海）完成封存。以上命令中的 `$B` 和 `$B-restore` 已分别留存快照和演练结果，各约 906 MiB。再次演练请改用新目标，如 `"${B}-restore-2"`。两个目录的清单 SHA 与上方锚点相同，115 个载荷文件通过字节校验，另有清单一份。目录 0700，文件 0600。恢复后额外执行 SQLite integrity_check 得到 ok，外键无异常。

| 校验对象 | 数量 | SHA-256 |
| --- | ---: | --- |
| zqtrade.db | 1 | `cf1de2d087ef3b525fb16bad222703196666e69df70af658afbbad87288c1e25` |
| 主库成员、输入、入口、结果 | 243 | `4e308fb3c483772800cd1b820919335b9a5d982e0609317fa60401c68ffe766d` |
| 留出集成员、输入、入口、结果 | 93 | `d82cc1e68af87e2c6e25f2887a915b1ae752219f84076adf723560cba14ad57f` |
| labels | 243 | `2ef2b67edb7a665e19082a2bbf61bb52b1aa1f77ec11a6479edbfb5bea47d01b` |
| label_revision_history | 1050 | `8b3ae9ae927965f45abbfca6056a8a23fd95f5ce98626bb1d8174e8e4a102ef8` |
| gt_annotation_reviews | 334 | `017e437ff1b2ec82aad8240e103dc3b397288b5b8a37b110fe4a4190e79a0f44` |
| requirements.lock.txt | 88 个依赖 | `71cf6362ba6e0edf598b17f39ee2619200c087a4742f49e222ecf150ef1bfc90` |

- 全部 336 个样本 ID 和 336 个评估输入摘要分别唯一。主库视图 243 例六维及评分卡与正式记录逐一相符。留出集 blind-dl-entry-v1 9 例、blind-sf-stages-v1 18 例、hourly-review-20261209 60 例、sf-ready-20261128 6 例。
- 主库 228 例可直接读到原始冻结小时线，15 例从 gt_analysis_inputs 读取。14 条原始和评估摘要不同，按已封存的代码处理，其中 12 条 A 股确认收线标签、2 条美股按交易时段推导收线。未引入日线或新行情。
- 人工复核 334 行涉及 166 个样本。按各样本最大 id 取最新、排除 resolved，160 条带人工内容，其中 27 条带 system_entry，133 条缺入口。只保留证据，不将这些人工值视为与系统同入口。另验 gt_context_reviews 159 行、gt_context_review_history 550 行、gt_cutoff_revision_history 15 行、stock_market_time_revisions 3 行，摘要见清单。
- 8000 仅用 GET。前后 /api/health 均 ok。逐例读取 `/api/stocks/{id}?include_teacher=false` 及同一路径的 evidence、rating、annotation-review 子资源。228 条原始行情重算摘要，另 15 条用副本已准备行情与 rating 返回的 input_sha 核对。243 条的正式版本、预测、入口、等级、历史 AI、最新复核修订号与人工内容均匹配。
- 逐例读取 `/annotations/test-set/{batch}/{id}` 及其 annotation-review。93 条页面的 displayedSystemEntry 和六个 data-sealed-grade 与本版冻结行情、回执一致。页面未直接披露完整版本号，按正式回执核对显示内容。未触发图表渲染、重评或通知。
- 执行 `"$PY" -m unittest discover -s tests -p 'test_v1_recovery.py'` 通过 12 项，`"$PY" scripts/test.py` 离线通过 25 套。专用测试独立运行，未改动公共套件清单。OpenSpec 全量严格校验通过。
