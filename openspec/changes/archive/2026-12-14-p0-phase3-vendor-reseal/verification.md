# P0 Phase 3 Step 4 校验证据

| 检查 | 结果 |
| --- | --- |
| 全库盘点 | 336/336。SQLite 243 条，blind-dl-entry-v1 9 条，blind-sf-stages-v1 18 条，sf-ready-20261128 6 条，hourly-review-20261209 60 条。输入、原生回执和摘要的缺失与重复均为 0。 |
| Layer 1 候选原生回执 | 336/336 逐字段一致，差异 0。 |
| Layer 2 候选存储与展示投影 | 243/243 逐字段一致，差异 0。候选经 `record()` 写入内存 SQLite，按生产视图 SQL 读取 `gt_rating_library`。 |
| Details/basis | 8/8 一致，差异 0。样例覆盖 DL/PT/LK/SF/TY/DN、ZTS、600820、601995 和文件式样本。 |
| 外部路径访问 | 路径审计已启用，违规访问 0 次，工作进程错误 0。 |
| 离线单测 | `venv/bin/python tests/test_rating_parity.py` 通过 9 项，退出码 0。 |
| 项目离线测试 | `venv/bin/python scripts/test.py` 通过 24 个测试套件，退出码 0。 |
| OpenSpec | `openspec validate --all --strict` 通过 5 项，退出码 0。 |

盘点来自旧发布 `e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab` 的封存回放清单。校验清单字节 SHA、336 份原生回执字节 SHA、四批发布封签、各例冻结输入 SHA、source SHA 和截止时间。用原收线前缀及该根时间复算 `entry_sha`。候选当前使用 `runtime_manifest.json`，清单 SHA 为 `e42fa5b81fbf0b7130702ec8b4139d060083dad027e081d6b3f19db0f97852f3`，原生回执沿用原发布身份。

详情基线来自旧 Worker 捕获结果。ZTS、DOCS、600820、601995、000400、GEN、002756、000423 的线、标记、范围和标签见 [golden_basis.json](golden_basis.json)。DOCS 覆盖 DN 动能标记 `[457,458]`，601995 覆盖 PT 价带与 LK、TY 区间。

| 样本 | 两层核对结果 |
| --- | --- |
| ZTS、688343、MSTR | 原生 `dl_boundary` 均与黄金一致，因缺少有效 `previous_balance`，三例入库投影均按规则省略该字段。 |
| 600820 | 存储投影保留 `dl_boundary` 和 `previous_balance=[128,173]`，`dl_release_basis()` 复算通过，展示标记为 `[192,238]`。 |
| 601995 | `c57a240d-6b6d-4dd1-b005-05580dc4363a` 原生回执为 K237 做空，六维 `S/B/B/1st/C/不适用`。入库裁决为 DL=C、其余不适用，`span=[164,233]`，展示标记对应 K165–K234。独立复核凭据中的 `input_sha`、`entry_sha`、来源、理由、SF/TY 观察及「近两周没机会」与 SQLite 投影一致。 |

601995 的冻结输入 SHA 为 `3d3ab0f72a62138ef91837f7abe21c7153afc282644bc5b5cabcd5a25546e7d2`，入口 SHA 为 `84e58eab0ebd6fbda5d7e39f6b9e094211a79b0fe1ec8935cf8950674081734a`。裁决来源为 `20261207_DL复核17条-102106/复核凭据.json`，来源文件 SHA 为 `4928a9d1df709dded3616924f1d32961f6dc2998b51d61caa28517f9efd52f65`。

执行入口

```sh
venv/bin/python scripts/verify_rating_parity.py --inventory --json
venv/bin/python scripts/verify_rating_parity.py --all --forbid-external-paths --json --output /tmp/zq_phase3_parity_336.json
venv/bin/python tests/test_rating_parity.py
```

盘点明细位于 `/tmp/zq_phase3_inventory_336.json`。全库报告位于 `/tmp/zq_phase3_parity_336.json`，全库命令退出码为 0，报告 SHA-256 为 `8e66a20d315ed0d7c58e58df5532427853c3bc8067666bf30e1eca04eb34395c`。

# P0 Phase 3 Step 5A 重封证据

候选发布为 `201b92fae25a3f458600e349c70ff225ec7484243426d5ebcd929345788f0c5e`。
`seal_rating_bundle.py --generate` 重跑生成同一 SHA。严格验签覆盖 870 项，其中 104
个模型和 1 份依赖锁，缺失、意外漂移、允许漂移均为 0。架构门禁通过。

异地工作区位于 `/tmp/zq_trade_portability_check`。封存验签、架构检查、DN Worker、
详情 Worker 的退出码均为 0。两支 Worker 在 600820 的同一冻结输入上返回相同原生回执。
CPython 审计钩子与文件状态探针禁止访问 Work、gt173 和原仓库业务文件，越界记录为 0。
隔离进程使用原 venv 及其指向的 CPython 运行时，系统路径仅供运行时依赖使用。

隔离库演练从生产库的只读 SQLite 一致性备份开始。按冻结键接续旧版存储投影，独立门禁通过当前 Worker 复算原生回执及入库投影。
迁移前核对 243 条有效绑定，首轮新增 243 条，同版重试新增 0 条。视图仍返回全部 1,353
只股票，其中 243 条具有 GT 评级。逐条读回 243 个评级 API 投影，切换前后仅发布身份变化。
601995 保留输入和入口 SHA、裁决来源、区间 K165–K234、理由、SF/TY 观察及机会组。
ZTS、688343、MSTR 的存储投影省略 `dl_boundary`，600820 保留该字段。
3,447 条既有评级和 9 张冻结输入、人工标注、复核及上下文表逐项一致。回退恢复原视图 SQL 和读取结果。
601995 的实际详情模板和评级 HTTP 路由在隔离数据库的进程内请求中均返回 200，
覆盖切换前、切换后与回退后。单测用注入的 DDL 错误核对事务失败时视图和新增评级一起回滚。

测试集按候选、`e8376b032a7d`、TY、SF、LK 的顺序选取批次回执。本阶段沿用旧批次文件。
旧 vendored 来源清单的只读审计通过 858/858。四批回执分别回读 9、18、60、6 条。
全量重封门禁退出 0。由原仓库启动独立 Worker 进程并屏蔽 Work 与 gt173，对候选与旧版
各自核验发布身份后逐字段比较。原生回执 336/336、入库及视图投影 243/243、详情取证 8/8
相同，三个口径的差异均为 0，外部路径访问与工作进程错误均为 0。全量明细见
`/tmp/zq_phase3_parity_336_resealed.json`，文件 SHA-256 为
`b2588d167d1fd8a148d7427f077dbddb16296f9495726682386576a12e4568b9`。
演练工作区及隔离数据库已清理。

应用离线测试 24 套退出 0，OpenSpec 严格检查 5 项退出 0。
生产视图、指针切换及 8000 浏览器验收留在独立发布窗口。

# P0 Phase 3 Step 5B 评审修复

Step 5A 候选为 `201b92fae25a3f458600e349c70ff225ec7484243426d5ebcd929345788f0c5e`。
Step 5B 重封候选为 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。
生产库视图绑定为 `e8376b032a7d`。

- 封存验签通过 876/876，覆盖 104 个模型和 1 份依赖锁，缺失、漂移及 vendor 字节码均为 0。DN 和详情 Worker 的静态仓库导入递归盘点为 82/82，补封 `gt_rating_display.py` 及另外 5 个模块。
- 迁移事务逐条复算 243 个 `input_sha` 和 `entry_sha`。按样本 ID 排序，对旧版已验收的样本 ID、输入 SHA、来源 SHA、cutoff 与 JSON 投影计算规范摘要，值为 `76aa223df1177a650398ee68082753e1e9e2be45e70a2db90edae0e2279f5270`。候选行以同一基线校验，保留 601995 裁决及四个 DL 边界样例的投影规则。
- 演练 B 从生产库做只读一致性备份。篡改一条普通样本的输入 SHA 后迁移中止，视图和行数保持原值。恢复摘要后首轮新增 243 行，重试新增 0 行，243 条评级 API 投影逐条一致。回退并运行 `init_db()` 后，旧视图 SQL、1,353 条视图读回、3,447 条旧发布评级均一致。切换前、切换后、回退重启后的 601995 详情 HTTP 状态均为 200。
- 四个真实测试批次分别读回 9、18、60、6 条，均使用通过完整性校验的 `e8376b032a7d`。单测覆盖空目录、缺失输入、缺失成员和摘要不符时沿历史顺序回退。
- `scripts/check_architecture.py --check-bundle --json` 退出 0，五项检查通过。项目离线测试 24 套退出 0，OpenSpec 严格检查五项退出 0。
- 演练 A 在 `/tmp` 异地工作区进行，阻断 Work、gt173 和原仓库路径。严格验签、架构门禁、600820 DN 和详情 Worker 均退出 0。两支 Worker 回执与同一黄金回执逐字段一致，禁止路径访问 0 次。A/B 的异地工作区和隔离数据库均已清理。
- 对最终候选重跑 `venv/bin/python scripts/verify_rating_parity.py --all --forbid-external-paths --json --output /tmp/zq_phase3_parity_336_final.json`，退出 0。原生回执 336/336、入库及视图投影 243/243、详情取证 8/8 逐字段一致，差异、禁止路径访问和 Worker 错误均为 0。报告 SHA-256 为 `b4169b4c39bb2a211f1bd716f1047a1e085917239aa9b75c203017c5b928ce1c`。

## 8000 在线只读回读补充（2026-12-13）

- `/api/health` 返回 HTTP 200（`status=ok`，`database=ok`）。
- `/api/gt/evaluation` 返回 HTTP 200，线上绑定 `release_full=ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。243 条样本中 `review_accurate=121`、`review_doubtful=39`。
- `/annotations` 与 `/annotations/evaluation` 返回 HTTP 200。601995 详情 `/stocks/c57a240d-6b6d-4dd1-b005-05580dc4363a` 与 `/api/stocks/c57a240d-6b6d-4dd1-b005-05580dc4363a/annotation-review` 均返回 HTTP 200，复核状态为 `status=accurate`。
- 4 批测试集全部绑定 `ac2ef26f108e`，分别为 `blind-dl-entry-v1`（9）、`blind-sf-stages-v1`（18）、`sf-ready-20261128`（6）、`hourly-review-20261209`（60）。每批首例 `/annotations/test-set/<batch>/<id>` 实测均返回 HTTP 200。
- 已修复 `scripts/verify_rating_parity.py` 的 `BASIS_GOLDEN` 解析，优先使用 active，回退至 archive 最新目录，归档路径阻塞已解除。
- 本次仅完成 4.2 线上只读回读，未在生产 8000 演练回滚。1.2 / 3.2 / 3.4 的离线持久化备份、异地全量隔离回放及 18080 原子切库/回退与浏览器实测，仍待后续隔离窗口补齐后方可归档。

## 1.2 / 3.2 / 3.4 隔离收口与 18080 浏览器实测（2026-12-13）

- **Task 1.2（持久离线备份）**：备份落盘至 `data/backups/p0-phase3-vendor-reseal/`（已 gitignore）。`zqtrade_consistency_backup.db`（SHA-256：`a925608f6f77b03fd406c4f93811614126185b2def37b4eea40575c298485a38`）的 `PRAGMA integrity_check` 返回 `ok`。`backup_manifest.json`（SHA-256：`22e1d64e707a871782c592c35b032826b1629e3a542be9b724a52af2e25716f3`）记录两版视图 SQL、清单、黄金基线、601995 裁决证据，以及 336/336 原生回执 SHA 与两版各 243/243 有效绑定的读回核验。
- **Task 3.2（异地全量 336 Layer 1）**：在干净的 `git archive` 副本 `/tmp/zq_p0_phase3_drill/repo_32` 运行 `--all --forbid-external-paths`，退出码为 0。原生回执 336/336、入库投影 243/243、详情取证 8/8 逐字段零差异，禁止外部路径访问与 Worker 错误均为 0 次。报告落盘至 `data/backups/p0-phase3-vendor-reseal/parity_336_offsite.json`（SHA-256：`e374c73159a097c4e90bf8e641a690a4ba0fd62793ea6eaa9c47ff735c87295e`）。
- **Task 3.4（隔离切库、失败回滚与 18080 真实浏览器回读）**
  - 隔离库回退至 `e8376b032a7d` 后，视图 SQL 与 243/243 条绑定均与旧版一致。强制事务失败后，原视图与 243 行完整恢复。正向切换至 `ac2ef26f108e` 后，243/243 条绑定一致。
  - 在隔离 18080 服务的切换态（`ac2ef26f108e`）与数据库回退态（`e8376b032a7d`），均用真实浏览器逐页打开 `/annotations`、`/annotations/evaluation` 与 601995 详情页（`c57a240d-6b6d-4dd1-b005-05580dc4363a`）。页面均返回 HTTP 200，控制台无报错。243 条样本、601995 的 DL=C（K165–K234）、人工复核「结果准确」及原 AI 备注均完整可见。评测对比页顶部 Release 标签读取 `active_release.json`。数据库视图回退后，库视图和样本绑定恢复旧版，并保留原有指针兼容性。
- **Task 4.2 说明**：前述 8000 在线只读回读确认发布为 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`，`/api/health`、`/annotations`、601995 详情与 4 批测试集入口均返回 HTTP 200。结合 18080 隔离切库及回退后的浏览器实测，发布验收闭环在生产 8000 服务无扰动的情况下完成。
