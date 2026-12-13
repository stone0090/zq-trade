## Context

以封存发布 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366dec327728b866fbbbdf` 和原冻结输入 SHA 为基线。原版的完整自动入口、固定入口各自与同版保存的 `prediction` 一致。固定入口使用原生候选坐标，完整自动入口还执行最外层选点。取证来自 `wave1_t2_300140_tgls.md` 的本地封存回放，在线 API 验收待后续进行。K 编号从 1 开始，源码区间从 0 开始。相关背景见 [Batch 1 PT 诊断](../unify-gt-structure-rating/batch1_pt_diagnosis.md)。

下文源码基于 `core/rating_engine/vendor/work/协调/20261129_GT正式DN/20261209_GT联合整理结构/`。发布接线见 `core/rating_engine/pipeline.py:38–50`。短窗资格在 `第三阶段/短价带共用试验/short_platform.py`，既有平台资格在 `shared-v22/runtime/gt_rating_qualification.py`。

GT ID 为 `700474e8-88d3-480e-8b9f-42ab1941c9a1`，冻结 240 根小时线，自动与固定入口均为 K229 做空。六维为 S/B/B/2nd/A/A，机会档为近两周没机会。

## Decisions

- 原带为 5.105–5.135。原生资格在 52 根短窗调用 `recovered_waiting_platform`。K229 OHLC 为 5.06/5.06/4.90/4.93，状态为 `first_outside_close`，无区间接触，等待检查返回空。随后 `short_platform.py:6–8,48–50` 将 `settled_platform_traversal=False` 传成空证明，父窗和重叠备选尚未完整复核便保留 PT=B。
- K220–228 的重置为 `unbounded_contact`。起始侧为上方，后继侧与后继根缺失，K224–228 实体触及远侧，K224、225、227 被记入 `origin_side_closed_beyond`。短窗检查记录连续越界区间、越界收盘、接触边界、独立退离及返回。K229 启动根不得补足恢复证据。沿用 `gt_rating_qualification.py:94–100` 的完成穿越定义。
- 按原父窗候选左端 K1、K45、K53 复核。重点给 K1–228 的 5.077–5.113、K53–228 的 5.076–5.114 独立出具父窗归属和恢复证据，同时运行 `disjoint_protection.py` 的独立价带保护。已有历史重置及两组回访只是待核线索。
- 资格结果区分通过、证据不足和失败。全部适用价带证实失败时调用 `short_platform.py:95–126` 的原生控制复算。有效备选按实测重评并记录转换依据。

## Risks / Trade-offs

普通末次试价、仅影线越界及有效直接启动容易与连续实体越界混淆。连续根数阈值由训练正反例确定，避免按本例五根硬编码。用已有恢复及多空镜像验证边界，备选归属缺证时输出待核依据。
