# ZQ-Trade 问题清单

**GT-18 · 2026-12-15**　V1 旧预览使用固定坐标，容易与独立产品混淆。移除页面、比较 API 和仅供该实验的分析及试标代码。保留原 GT 三方复核、试标历史和旧书签 /v1。见[封板记录](../docs/V1_FINAL.md)。

> **2026-12-15 [V1 封板](../docs/V1_FINAL.md)。** 下文均为历史记录。保留未决问题及原始证据，GT-16、GT-17 暂停。仅在明确重启维护时处理 V1，独立 V2 不继承本清单。

试点目标是让 GT 库的现行评级、三方标注和回归结果可以追溯到同一冻结证据。同类新样本追加到已有问题；证据有实质区别时开新条目。

## 历史入口（2026-12-14 晚）

[集成验收与十例结果](../docs/V2_INTEGRATION_20261214.md) · [下一批交接](../docs/NEXT.md) · [重构路线图](../docs/REFACTORING_PLAN.md)｜A–G 本批已合入本地 master 并发布 8000。主库 243 条，测试集 93 条，存疑 34 条，准确 126 条。TVTX、TDAY 复核已修复并在隔离副本验证，生产人工状态未改。新版 AI 在相同 10 条训练事件完成两版独立标注，未覆盖历史 AI。

- GT-16：V2 固定坐标诊断覆盖 2/243。优先补同窗 DL、PT、历史截止的可信来源。自动评级未接入。
- GT-17：修订版 AI 在十例中 LK 全 B，人工 SF=2nd 的五例均未对应。暂停扩批，待核原始入口、结构及分档依据。旧批次计数仅供追溯。

## 历史基线与批次进展

先处理用户在 GT 库标出的 53 条「结果存疑」。8000 实际回读中，43 条已填等级与系统有分歧，4 条已填等级一致但六维未齐，6 条只有说明。43 条的第一处等级分歧集中在 LK 20 条、PT 13 条，先从 GT-03 复核。LK 第一处分歧中最多的是系统 B、人工不适用（8 条），其次是系统 A、人工 B（6 条）。PT 第一处分歧中最多的是系统 A、人工 B（5 条），其次是系统 C、人工 B（4 条）。

逐条依据冻结行情、实际收线和方向核对人工、系统与 AI，记录错因、修正结果和仍缺的证据。用已解决条数和 8000 回读验收本批，保留原人工值与复核历史。另抽的 60 条已补入 GT [测试集详情索引](changes/unify-gt-structure-rating/visible-evaluation-batch.md)。

2026-12-12 轻量第一弹完成：`docs/TRADING_RULES.md` 已与新版 `zuanqian-trading` Skill 同步；前端 `web/templates/gt_annotation_review_scripts.html` 已修复 `PT=C` 不再误覆盖 `LK` 为 `不适用` 并发布至本机 8000；首批 14 条（9 条 `PT=C` + 4 条已追平 + `600864` 哈投股份）已通过 8000 复核接口核销为「结果准确」，保留历史 `doubtful` 记录与原始备注，GT 存疑总数由 **53 → 39**，结果准确由 **107 → 121**。该批核销后的跟进入口：[39 条存疑决策简报](../docs/GT_39_DOUBTFUL_BRIEF.md)（原 53 条基线见 [53 条基线简报](../docs/GT_53_DOUBTFUL_BRIEF.md)）。

Stage 3 的 Batch 1 PT 复核已收口。8 例中 3 例经 8000 API 核销为「结果准确」，保留原存疑历史。存疑 **39 → 36**，结果准确 **121 → 124**。见 [36 条存疑简报](../docs/GT_36_DOUBTFUL_BRIEF.md)与 [Batch 1 PT 诊断](changes/unify-gt-structure-rating/batch1_pt_diagnosis.md)。

Batch 2 已完成 5 例 PT A/B 分歧取证，在 `ac2ef26f108e` 核验 36/36 名单及六维整例一致、216/216 单维一致，可直接核销 0 例。300140 和 TGLS 分别进入 [未完成穿越恢复提案](changes/fix-pt-300140-unbounded-recovery/proposal.md)与[长包络同结构提案](changes/fix-pt-tgls-envelope-structure/proposal.md)。

36 条存疑已全部完成 `ac2ef26f108e` 只读取证（待人工确认核销 4 例、待查引擎缺陷 15 例、待人工裁决/补证 17 例，均保留原 `doubtful` 状态等待确认）。

| 编号 | 问题 | 证据与范围 | 状态 |
| --- | --- | --- | --- |
| GT-01 | 人工复核入口的记录与展示 | 新人工复核绑定所用入口。按用户要求撤下详情页入口面板。AI 的历史理由核对见 GT-07。 | [复核入口绑定已发布](changes/archive/2026-12-08-gt-review-entry-provenance/verification.md)，[界面展示已撤下](changes/archive/2026-12-08-remove-gt-review-entry-display/tasks.md) |
| GT-02 | TY 判定分歧如何传递到 DN | 13 条同入口分歧中，603290、TGLS、HE、PNR 已复算标准资格。其余九条有 A/B 级差，核查尾部取段及等级依据。 | 已发布确认范围，九条级差待核 |
| GT-03 | DL、PT、LK 可能用了不同对象 | 002737、PNR、000786、301301 已按实际试价轮数改判 PT=C。600535、688213、688363 和 TGLS 仍需核实主结构或价带。 | 已发布可复算的改判和图表证据。000786 仍有 LK 分歧 |
| GT-04 | SF 把箱内往返当成先行释放 | 通威 600438、600511、300459 按各自原入口订正。确认属于二次释放的九牧王和 603168 保留 2nd。 | 已发布，固定输入验收通过 |
| GT-05 | 人工 DL=S 的整理段归属存疑 | 300346 固定 K240 做空。短候选 15 或 52 根，107 根的宽候选含更早下行和下移低点。 | 保留人工原值，待核宽窗起点及结构归属 |
| GT-06 | 部分系统 TY 通过档的保存区间只有三根 | 12 条中八条用同一启动的合格四根，三条按证据止步。600483 的人工意见与同入口可复算结构冲突。 | 已发布确认范围，600483 待核 |
| GT-07 | AI 标注的理由或评级可能引用不同的证据 | 603290 和通威的已证错误已写回。101 条文本含评估点之后的 K 编号，其中部分是明确的图末复盘。 | 两条已回读，历史原入口不明的记录继续核查 |
| GT-08 | Skill 中的争议示例与证据要求 | 两套 Skill 补充同结构、启动顺序和固定输入要求，移除 TGLS 的无条件示范。 | 已安装，旧新版独立判读和格式验证完成 |
| GT-09 | 历史存疑状态与当前证据可能不同步 | 通威、603290、601298、EFOR K300 重核后已标为准确。新增通过档价带绑定校验。 | 8000 已回读，人工表单原值保留，存疑 59 降到 55 |
| GT-10 | 前端 PT=C/LK 解耦、规则同步与首批 14 条核销 | docs/TRADING_RULES.md 与新版 Skill 同步；gt_annotation_review_scripts.html 修复 PT=C 误填 LK；首批 14 条（9 条 PT=C + 4 条已追平 + 600864）经 8000 核销。 | 已发布 8000，存疑 53 降至 39（见 [39 条简报](../docs/GT_39_DOUBTFUL_BRIEF.md)） |
| GT-11 | Batch 1 PT 价带与恢复复核收口 | 002429、FLEX、002459 经 8000 API 核销，存疑 39 → 36，准确 121 → 124。 | 300140 与 TGLS 待分别开分支并通过独立 OpenSpec 变更修复。603898、POWI 待人工裁决，GHM 待补证。 |
| GT-12 | Batch 2 PT A/B 5 例取证与 36 条零漂移核验 | [Batch 2 PT 诊断](changes/unify-gt-structure-rating/batch2_pt_diagnosis.md)记录冻结入口、原生 PT 回执及三方六维。 | 可直接核销 0。600831、NMAX、002877、BWA 待查引擎，002044 及 NMAX SF 待人工裁决。 |
| GT-13 | Batch 3 LK 10 例只读取证 | [Batch 3 诊断](changes/unify-gt-structure-rating/batch3_lk_diagnosis.md) | 建议 accurate 0 例、疑似缺陷 4 例、需人工裁决 6 例。 |
| GT-14 | Batch 4 DL 与纯备注 9 例只读取证 | [Batch 4 诊断](changes/unify-gt-structure-rating/batch4_dl_notes_diagnosis.md) | 建议 accurate 2 例、疑似缺陷 3 例、需人工裁决 4 例。 |
| GT-15 | Batch 5 SF/TY 7 例只读取证 | [Batch 5 诊断](changes/unify-gt-structure-rating/batch5_sf_ty_diagnosis.md) | 建议 accurate 2 例、疑似缺陷 2 例、需人工裁决 3 例。 |

[GT-02 至 GT-08 验收记录与逐例结果](changes/archive/2026-12-09-align-gt-rating-evidence/verification.md)

[GT-09 发布验收和剩余 55 条争议](changes/archive/2026-12-09-reconcile-gt-doubtful-reviews/verification.md)
