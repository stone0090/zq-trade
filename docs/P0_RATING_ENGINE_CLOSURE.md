# P0 Rating Engine Runtime Closure

Release: `e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab`. Manifest: **1648 files**.

关联现有变更：[unify-gt-structure-rating](../openspec/changes/unify-gt-structure-rating/)。本里程碑仅添加诊断与黄金对照工具，不迁入或切换评级规则。
本报告是所选冻结小时行情上的观察闭包，不是未执行分支的静态完备证明。仓库依赖表仅列项目源文件，排除 venv；环境文件访问仍保存在 JSON 的 all_accesses 中。
全部文件访问由子进程审计记录；meta_path、importlib、runpy、builtins.open、io.open 钩子在加载入口前安装，覆盖整个评估生命周期。
使用 3 个独立持久子进程，各自在首样本前完整核验 release；随后复用已初始化的 rate（历史 PT 审计钩子禁止重新打开外层 manifest），不重复安装补丁。
仅用于计算 SHA 的读取单独归类，不计入实际数据闭包；执行事件证明 Python 被加载，不能仅凭读取 .py 推断导入。
连接 mode=ro 且 PRAGMA query_only=ON；子进程禁止文件写入、子进程启动和网络连接。

## 精确汇总

| 范围 | 文件数 | 字节 | MiB | Python 行数 |
|---|---:|---:|---:|---:|
| external_python | 1328 | 20022711 | 19.095145 | 534621 |
| external_data | 139 | 14669301 | 13.989736 | 0 |
| repository | 148 | 882972 | 0.842068 | 17635 |
| other_external_data | 3 | 17843 | 0.017016 | 0 |
| Work Python | 569 | 2547901 | 2.429868 | 55605 |
| local-share Python | 759 | 17474810 | 16.665277 | 479016 |
| external .json | 35 | 4083205 | 3.894048 | — |
| external .joblib | 104 | 10586096 | 10.095688 | — |

体积采用 MiB = 1,048,576 bytes；十进制 MB = bytes / 1,000,000。Python 行数按 bytes.splitlines() 计，包含无末尾换行的最后一行。

外部 .json/.joblib 合计：14669301 bytes = 14.669301 MB = 13.989736 MiB。


最大外部数据文件：`/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/父窗和轮廓.joblib` — 1376550 bytes (1.312780 MiB)

## 版本与 SHA 放行

仓库 scripts/gt_rating_dn.py 停在 f7a52d7893e8，仓库 dl_failed_departure.py 为 2535de66；现网视图、243 条评级及 basis worker 的调用契约对齐 e8376b032a7d。
本次实际执行外部 stage，加载其自身的 38381427 版 dl_failed_departure.py；未修改历史文件。
仅在各层 sha() 的内存包装中对以下两条精确路径返回 manifest 期望摘要，其余 1,646 项仍逐项调用原 sha，manifest 自身摘要也严格核验：

- `/Users/stone/Code/github/stone0090/zq-trade/web/config.py`
- `/Users/stone/Code/github/stone0090/zq-trade/web/services/gt_holdout.py`

## 样本覆盖

| ID | 覆盖标签 |
|---|---|
| 2ef7d531-d91d-594f-bc00-177e7d558ef6 | cn, platform_short_window, pt=C, short |
| 0380787e-0857-49f0-a5fd-63e4d046781c | dl=C, long, us |
| 07f0c730-cb6f-491b-a648-fe9d8dc9c3e0 | cn, complete-six, long |
| 14edfc31-42bc-4b84-aecb-c16e05badc7a | dl=C, hk, short |
| 253069e9-267f-484e-b654-ea9f1e541114 | cn, long, reentered_parent |
| 4ed3e164-9b36-42f6-ae94-5b7fffd9eda9 | cn, platform_prelaunch, pt=C, short |
| 4efe8702-a112-5b97-82cd-852ef4e38dc4 | cn, long, reselected_platform |
| 64d8996e-b557-4009-9f7e-04752441e5bf | cn, long, platform_recovery, pt=C |
| 77653bb5-d60f-4bbe-a344-bb90701ec03b | cn, joint_platform, pt=C, short |
| 9c85c84e-c0e1-53d1-9ac7-7c8a336ba533 | cn, dl=C, dl_boundary, short |
| ae29e34c-92df-4be2-847d-f668574a270a | cn, long, sf_prelaunch_rebounds |
| 005cf20f-e031-4038-8bb4-61a0b72efe6c | long, us |
| 00b0c2d5-27fa-4152-9ef5-23b45cbbef91 | cn, short |
| 011028fd-85be-5498-96d3-97bd80efcbaa | cn, dl=C, short |
| 01b6de48-e6b3-44c3-8065-fa0edad62e98 | cn, long |
| 03385095-dfdd-45e1-a296-6e925d51b1d9 | long, us |
| 04606683-2a5d-4509-8812-1134534fd75d | dl=C, long, us |
| 04d795b0-82eb-45c4-946b-0b935e8a1b4e | dl=C, long, us |
| 05ddf979-b628-4d5b-8631-1ce33986e550 | cn, long |
| 083d9c7e-9e5d-4a96-ae79-8d68992229ef | cn, dl=C, long |

## 热补丁安装顺序

以下为 stage 安装链的实际调用进入顺序（含嵌套 bind/install）。补充安装探针完整通过同一 release 校验后，在首次 rate 调用入口受控停止，仅用于补全 __wrapped__/__globals__ 覆写符号；20 条样本另已完整评估。职责取源文件说明，符号来自运行时 namespace 前后比较。

```mermaid
flowchart TD
  Entry["stage/scripts/gt_rating_dn.py · e8376b032a7d"]
  Runtime["rating_worker.py · load"]
  Entry --> Runtime
  P0["retained_gate_family.py:install"]
  Runtime --> P0
  P1["quote_prefix.py:install"]
  P0 --> P1
  P2["dl_prior_rotations.py:bind"]
  P1 --> P2
  P3["评级接线.py:install"]
  P2 --> P3
  P4["延续接线.py:install"]
  P3 --> P4
  P5["共用门禁.py:install"]
  P4 --> P5
  P6["previous_sf_band_reentry.py:install"]
  P5 --> P6
  P7["dl_failed_departure.py:install"]
  P6 --> P7
  P8["disjoint_protection.py:install"]
  P7 --> P8
  P9["short_platform.py:install"]
  P8 --> P9
  P10["pt_tail_overlap.py:install"]
  P9 --> P10
  P11["gt_rating_qualification.py:install"]
  P10 --> P11
  P12["current_watch_rule.py:install"]
  P11 --> P12
  P13["dl_replacement.py:install"]
  P12 --> P13
  P14["dl_double_break_recovery.py:install"]
  P13 --> P14
  P15["dl_recover_balance.py:install"]
  P14 --> P15
  P15 --> Validate["strict release validation"] --> Rate["patched rate · frozen hourly dataset"]
```

1. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py:10` `install` — Keep the original DL veto when an LK confirmation requests unavailable PT.
   覆写：`arg0.prior_runtime.__globals__.prior_runtime`
2. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py:8` `install` — Require enough closed candles before sending an inherited candidate to DL.
   覆写：`arg0.prior_runtime.__globals__.prior_runtime`
3. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py:31` `bind` — Retain a long DL when the alleged new zone had already traded and returned.
   覆写：`arg1.prior_runtime.__globals__.load_candidate`
4. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py:10` `install` — Bind the frozen DL window repair to the published automatic market entry.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
5. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py:7` `install` — Apply the audited continuing-departure check after the current DL guard.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
6. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py:31` `install` — Apply the same confirmed DL scope after every standard S promotion.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
7. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py:114` `install` — SF: distinguish failed probes of the active PT edge from an earlier release.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
8. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py:130` `install` — Check whether a failed directional displacement separates two DL areas.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
9. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py:51` `install` — Retain a short PT grade while a separate earlier-established band needs rebinding.
   覆写：`arg0.coarse_upper_bound.__globals__.short_window_proof`
10. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py:129` `install` — Research-only PT qualification of an actually used short price window.
   覆写：`arg0.completed_platform_rounds.__globals__.platform_qualification`
11. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py:128` `install` — Keep the last test counted for PT outside the same launch's adjustment.
   覆写：`arg0.completed_platform_rounds.__globals__.platform_qualification`, `arg0.completed_platform_rounds.__globals__.standard_tail`
12. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py:767` `install` — Check standard GT qualification against the selected structure and launch.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
13. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py:504` `install` — Research whether the same retained platform is still worth monitoring.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
14. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py:38` `install` — Look for a late price-layer replacement before the fixed evaluation.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
15. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py:48` `install` — Retain the old DL route after two confirmed rotations reestablish its price area.
   覆写：`arg0.prior_runtime.__globals__.load_candidate`
16. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py:1496` `install` — Recover a missed mature DL only with repeated circulation in one price region.
   覆写：`arg0.rate`, `arg0.prior_runtime.__globals__.load_candidate`, `arg0.prior_runtime.__globals__.rate`

## 延迟安装与逐进程调用顺序

以下包含评估期间反复安装的 TY 分类器与 DL veto；计数为实际调用次数，完整调用进入顺序按进程分别保留。
子进程 1 安装计数：
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py` `bind` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py` `install` × 1
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_classifier.py` `install` × 222
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_preserved_veto.py` `install` × 222

调用顺序：retained_gate_family.py:install → quote_prefix.py:install → dl_prior_rotations.py:bind → 评级接线.py:install → 延续接线.py:install → 共用门禁.py:install → previous_sf_band_reentry.py:install → dl_failed_departure.py:install → disjoint_protection.py:install → short_platform.py:install → pt_tail_overlap.py:install → gt_rating_qualification.py:install → current_watch_rule.py:install → dl_replacement.py:install → dl_double_break_recovery.py:install → dl_recover_balance.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install

子进程 2 安装计数：
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py` `bind` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py` `install` × 1
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_classifier.py` `install` × 233
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_preserved_veto.py` `install` × 233

调用顺序：retained_gate_family.py:install → quote_prefix.py:install → dl_prior_rotations.py:bind → 评级接线.py:install → 延续接线.py:install → 共用门禁.py:install → previous_sf_band_reentry.py:install → dl_failed_departure.py:install → disjoint_protection.py:install → short_platform.py:install → pt_tail_overlap.py:install → gt_rating_qualification.py:install → current_watch_rule.py:install → dl_replacement.py:install → dl_double_break_recovery.py:install → dl_recover_balance.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install

子进程 3 安装计数：
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py` `bind` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py` `install` × 1
- `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py` `install` × 1
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_classifier.py` `install` × 301
- `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_preserved_veto.py` `install` × 301

调用顺序：retained_gate_family.py:install → quote_prefix.py:install → dl_prior_rotations.py:bind → 评级接线.py:install → 延续接线.py:install → 共用门禁.py:install → previous_sf_band_reentry.py:install → dl_failed_departure.py:install → disjoint_protection.py:install → short_platform.py:install → pt_tail_overlap.py:install → gt_rating_qualification.py:install → current_watch_rule.py:install → dl_replacement.py:install → dl_double_break_recovery.py:install → dl_recover_balance.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install → ty_classifier.py:install → dl_preserved_veto.py:install


## runpy 精确加载调用顺序（保留重复调用）

子进程 1，样本：2ef7d531-d91d-594f-bc00-177e7d558ef6, 14edfc31-42bc-4b84-aecb-c16e05badc7a, 4efe8702-a112-5b97-82cd-852ef4e38dc4, 9c85c84e-c0e1-53d1-9ac7-7c8a336ba533, 00b0c2d5-27fa-4152-9ef5-23b45cbbef91, 03385095-dfdd-45e1-a296-6e925d51b1d9, 05ddf979-b628-4d5b-8631-1ce33986e550。以下为进程内顺序，不推断进程间先后。

1. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py`
2. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py`
3. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py`
4. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py`
5. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py`
6. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py`
7. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/试算.py`
8. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py`
9. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
10. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py`
11. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
12. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
13. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
14. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
15. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py`
16. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
17. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py`
18. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py`
19. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py`
20. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py`
21. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py`
22. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py`
23. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
24. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py`
25. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py`
26. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
27. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
28. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py`
29. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py`
30. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py`
31. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py`
32. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
33. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py`
34. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py`
35. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py`
36. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py`
37. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py`
38. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py`
39. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py`
40. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/prior_worker.py`
41. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/正式行情入口.py`
42. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/正式行情入口.py`
43. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/正式行情入口.py`
44. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/旧价层与箱内试位.py`
45. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/父窗首次实体穿越.py`
46. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/完整父窗运行入口.py`
47. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/行情入口.py`
48. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/行情入口.py`
49. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/行情入口.py`
50. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/行情入口.py`
51. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/行情入口.py`
52. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-新肩收复核验/行情入口.py`
53. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-末段双窗推进/行情入口.py`
54. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-实体分位/行情入口.py`
55. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回撤宽度与压缩/行情入口.py`
56. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-成交层回访/行情入口.py`
57. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回层锁定/行情入口.py`
58. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-落底与推进/行情入口.py`
59. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-轮廓证据/行情入口.py`
60. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/独立运行.py`
61. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/行情入口.py`
62. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/固定入口试验.py`
63. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/窗口接入.py`
64. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/只移触价内沿/开发取证.py`
65. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档强反应/退回整理核心/开发核验.py`
66. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/开发核验.py`
67. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档待确认试价/开发核对.py`
68. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档末根新外沿/三轮检验.py`
69. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档启动从旧位外侧/开发检验.py`
70. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/带内旧位真实穿越/开发对照.py`
71. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/末轮实际触及/逐轮证据.py`
72. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/开发取证.py`
73. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮水平线可达/开发扫描.py`
74. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/行情核验.py`
75. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/剩余可达性.py`
76. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/取证.py`
77. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/在场试价.py`
78. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同带完整试价/开发取证.py`
79. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带扩展/有效域.py`
80. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带裁决/相同试价提名.py`
81. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/摆动独立提名.py`
82. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/开发验收.py`
83. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/分档对象消融/同组三轮核对.py`
84. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/55_旧库固定分母与DL逐例锁.py`
85. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定分母计分.py`
86. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/96_参考窗下三轮与全登记的包络.py`
87. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/实际门禁.py`
88. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/早窗取证.py`
89. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/同对象补轮.py`
90. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档.py`
91. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/取证.py`
92. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/穿越后恢复/开发验证.py`
93. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档已越旧位/开发对照.py`
94. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/候选窗检查.py`
95. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/低位试探与原平台/开发取证.py`
96. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较早已确认的实际穿价/开发取证.py`
97. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py`
98. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/当前段实际门禁.py`
99. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/跳空与同价计数.py`
100. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/研究库候选入口.py`
101. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/研究库候选入口.py`
102. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/研究库候选入口.py`
103. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/开市与重建退离.py`
104. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/研究库候选入口.py`
105. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/外沿重复内侧往返.py`
106. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/开发试价归属.py`
107. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/研究库候选入口.py`
108. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/较弱试价实体复核.py`
109. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/价位与启动整链.py`
110. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/开发事实.py`
111. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/研究库候选入口.py`
112. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/同价跨窗实际门禁.py`
113. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/接回整链.py`
114. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/开发取证-归属后.py`
115. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档-早窗证据.py`
116. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/空头门禁.py`
117. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/试价极值核对.py`
118. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/真实门禁上限/运行.py`
119. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/接回整链.py`
120. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/实际门禁.py`
121. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/收线未回缺口.py`
122. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/高位未收实际整链.py`
123. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/研究库候选入口.py`
124. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较近平台三轮退离/内部重选实际门禁.py`
125. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/研究库候选入口.py`
126. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/提名.py`
127. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/C否决复核/提名.py`
128. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末段推进尚未横住/规则.py`
129. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
130. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/规则.py`
131. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/行情证据.py`
132. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
133. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
134. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/开盘真实回访后再离开/行情证据.py`
135. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回层前回撤未破整理宽度/规则.py`
136. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
137. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
138. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/同层回撤后压缩/规则.py`
139. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
140. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两肩实体分位同向抬升/规则.py`
141. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两侧同层持续/规则.py`
142. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
143. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
144. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
145. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
146. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
147. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/新肩横住未收复旧层/规则.py`
148. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
149. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
150. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
151. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
152. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
153. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
154. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/判据.py`
155. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/判据.py`
156. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
157. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/判据.py`
158. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/双肩区间独立检验/肩部候选.py`
159. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/整段真实成交与留源/整段观察.py`
160. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
161. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
162. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/PT实访约束的整段/触带后收回.py`
163. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/双肩读数.py`
164. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/展示取证.py`
165. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
166. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
167. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
168. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/仅改SF观察截点.py`
169. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
170. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/跳空延续前的实体启动.py`
171. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/保留突破段的首根实体穿越.py`
172. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/同一价格区回踩后的再次启动.py`
173. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/已放行结构的后续再启动门禁.py`
174. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破回落确认单因素.py`
175. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破实体被连续收回.py`
176. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/旧结构耗尽后的首次完整收盘.py`
177. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/耗尽前完整交易日在新价层.py`
178. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/旧整理两端与连续释放.py`
179. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/持续运行是否已有反向摆动.py`
180. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/空头父窗排序单因素.py`
181. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/four.py`
182. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/selection.py`
183. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/relaunch.py`
184. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/break_gap.py`
185. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_gap.py`
186. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/drift.py`
187. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/wide_return.py`
188. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/adverse_gap.py`
189. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/short_pullback.py`
190. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/failed_push.py`
191. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_return.py`
192. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/early_gap.py`
193. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/two_sided.py`
194. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/consensus.py`
195. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/动能判级.py`
196. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/接回正式门禁.py`
197. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/120_独立反应全部可用价区的严格上限.py`
198. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/实际分档.py`
199. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/实际外沿/穿价选择.py`
200. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/共同试价区间.py`
201. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/不同阶段同价证据.py`
202. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/市场同价补窗.py`
203. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_window_handoff.py`
子进程 2，样本：0380787e-0857-49f0-a5fd-63e4d046781c, 253069e9-267f-484e-b654-ea9f1e541114, 64d8996e-b557-4009-9f7e-04752441e5bf, ae29e34c-92df-4be2-847d-f668574a270a, 011028fd-85be-5498-96d3-97bd80efcbaa, 04606683-2a5d-4509-8812-1134534fd75d, 083d9c7e-9e5d-4a96-ae79-8d68992229ef。以下为进程内顺序，不推断进程间先后。

1. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py`
2. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py`
3. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py`
4. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py`
5. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py`
6. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py`
7. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/试算.py`
8. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py`
9. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
10. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py`
11. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
12. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
13. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
14. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
15. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py`
16. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
17. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py`
18. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py`
19. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py`
20. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py`
21. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py`
22. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py`
23. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
24. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py`
25. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py`
26. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
27. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
28. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py`
29. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py`
30. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py`
31. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py`
32. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
33. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py`
34. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py`
35. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py`
36. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py`
37. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py`
38. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py`
39. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py`
40. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/prior_worker.py`
41. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/正式行情入口.py`
42. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/正式行情入口.py`
43. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/正式行情入口.py`
44. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/旧价层与箱内试位.py`
45. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/父窗首次实体穿越.py`
46. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/完整父窗运行入口.py`
47. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/行情入口.py`
48. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/行情入口.py`
49. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/行情入口.py`
50. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/行情入口.py`
51. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/行情入口.py`
52. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-新肩收复核验/行情入口.py`
53. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-末段双窗推进/行情入口.py`
54. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-实体分位/行情入口.py`
55. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回撤宽度与压缩/行情入口.py`
56. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-成交层回访/行情入口.py`
57. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回层锁定/行情入口.py`
58. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-落底与推进/行情入口.py`
59. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-轮廓证据/行情入口.py`
60. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/独立运行.py`
61. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/行情入口.py`
62. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/固定入口试验.py`
63. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/窗口接入.py`
64. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/只移触价内沿/开发取证.py`
65. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档强反应/退回整理核心/开发核验.py`
66. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/开发核验.py`
67. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档待确认试价/开发核对.py`
68. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档末根新外沿/三轮检验.py`
69. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档启动从旧位外侧/开发检验.py`
70. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/带内旧位真实穿越/开发对照.py`
71. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/末轮实际触及/逐轮证据.py`
72. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/开发取证.py`
73. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮水平线可达/开发扫描.py`
74. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/行情核验.py`
75. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/剩余可达性.py`
76. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/取证.py`
77. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/在场试价.py`
78. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同带完整试价/开发取证.py`
79. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带扩展/有效域.py`
80. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带裁决/相同试价提名.py`
81. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/摆动独立提名.py`
82. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/开发验收.py`
83. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/分档对象消融/同组三轮核对.py`
84. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/55_旧库固定分母与DL逐例锁.py`
85. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定分母计分.py`
86. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/96_参考窗下三轮与全登记的包络.py`
87. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/实际门禁.py`
88. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/早窗取证.py`
89. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/同对象补轮.py`
90. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档.py`
91. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/取证.py`
92. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/穿越后恢复/开发验证.py`
93. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档已越旧位/开发对照.py`
94. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/候选窗检查.py`
95. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/低位试探与原平台/开发取证.py`
96. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较早已确认的实际穿价/开发取证.py`
97. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py`
98. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/当前段实际门禁.py`
99. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/跳空与同价计数.py`
100. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/研究库候选入口.py`
101. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/研究库候选入口.py`
102. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/研究库候选入口.py`
103. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/开市与重建退离.py`
104. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/研究库候选入口.py`
105. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/外沿重复内侧往返.py`
106. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/开发试价归属.py`
107. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/研究库候选入口.py`
108. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/较弱试价实体复核.py`
109. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/价位与启动整链.py`
110. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/开发事实.py`
111. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/研究库候选入口.py`
112. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/同价跨窗实际门禁.py`
113. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/接回整链.py`
114. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/开发取证-归属后.py`
115. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档-早窗证据.py`
116. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/空头门禁.py`
117. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/试价极值核对.py`
118. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/真实门禁上限/运行.py`
119. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/接回整链.py`
120. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/实际门禁.py`
121. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/收线未回缺口.py`
122. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/高位未收实际整链.py`
123. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/研究库候选入口.py`
124. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较近平台三轮退离/内部重选实际门禁.py`
125. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/研究库候选入口.py`
126. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/提名.py`
127. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/C否决复核/提名.py`
128. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末段推进尚未横住/规则.py`
129. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
130. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/规则.py`
131. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/行情证据.py`
132. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
133. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
134. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/开盘真实回访后再离开/行情证据.py`
135. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回层前回撤未破整理宽度/规则.py`
136. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
137. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
138. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/同层回撤后压缩/规则.py`
139. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
140. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两肩实体分位同向抬升/规则.py`
141. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两侧同层持续/规则.py`
142. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
143. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
144. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
145. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
146. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
147. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/新肩横住未收复旧层/规则.py`
148. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
149. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
150. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
151. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
152. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
153. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
154. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/判据.py`
155. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/判据.py`
156. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
157. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/判据.py`
158. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/双肩区间独立检验/肩部候选.py`
159. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/整段真实成交与留源/整段观察.py`
160. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
161. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
162. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/PT实访约束的整段/触带后收回.py`
163. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/双肩读数.py`
164. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/展示取证.py`
165. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
166. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
167. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
168. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/仅改SF观察截点.py`
169. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
170. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/跳空延续前的实体启动.py`
171. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/保留突破段的首根实体穿越.py`
172. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/同一价格区回踩后的再次启动.py`
173. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/已放行结构的后续再启动门禁.py`
174. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破回落确认单因素.py`
175. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破实体被连续收回.py`
176. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/旧结构耗尽后的首次完整收盘.py`
177. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/耗尽前完整交易日在新价层.py`
178. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/旧整理两端与连续释放.py`
179. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/持续运行是否已有反向摆动.py`
180. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/空头父窗排序单因素.py`
181. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/four.py`
182. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/selection.py`
183. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/relaunch.py`
184. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/break_gap.py`
185. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_gap.py`
186. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/drift.py`
187. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/wide_return.py`
188. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/adverse_gap.py`
189. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/short_pullback.py`
190. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/failed_push.py`
191. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_return.py`
192. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/early_gap.py`
193. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/two_sided.py`
194. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/consensus.py`
195. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/动能判级.py`
196. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/接回正式门禁.py`
197. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/120_独立反应全部可用价区的严格上限.py`
子进程 3，样本：07f0c730-cb6f-491b-a648-fe9d8dc9c3e0, 4ed3e164-9b36-42f6-ae94-5b7fffd9eda9, 77653bb5-d60f-4bbe-a344-bb90701ec03b, 005cf20f-e031-4038-8bb4-61a0b72efe6c, 01b6de48-e6b3-44c3-8065-fa0edad62e98, 04d795b0-82eb-45c4-946b-0b935e8a1b4e。以下为进程内顺序，不推断进程间先后。

1. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py`
2. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py`
3. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py`
4. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py`
5. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py`
6. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py`
7. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/试算.py`
8. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py`
9. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
10. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py`
11. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
12. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
13. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
14. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
15. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py`
16. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
17. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py`
18. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py`
19. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py`
20. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py`
21. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py`
22. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py`
23. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
24. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py`
25. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py`
26. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
27. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
28. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py`
29. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py`
30. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py`
31. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py`
32. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
33. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py`
34. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py`
35. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py`
36. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py`
37. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py`
38. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py`
39. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py`
40. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/prior_worker.py`
41. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/正式行情入口.py`
42. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/正式行情入口.py`
43. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/正式行情入口.py`
44. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/旧价层与箱内试位.py`
45. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/父窗首次实体穿越.py`
46. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/完整父窗运行入口.py`
47. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/行情入口.py`
48. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/行情入口.py`
49. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/行情入口.py`
50. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/行情入口.py`
51. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/行情入口.py`
52. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-新肩收复核验/行情入口.py`
53. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-末段双窗推进/行情入口.py`
54. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-实体分位/行情入口.py`
55. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回撤宽度与压缩/行情入口.py`
56. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-成交层回访/行情入口.py`
57. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回层锁定/行情入口.py`
58. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-落底与推进/行情入口.py`
59. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-轮廓证据/行情入口.py`
60. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/独立运行.py`
61. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/行情入口.py`
62. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/固定入口试验.py`
63. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/窗口接入.py`
64. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/只移触价内沿/开发取证.py`
65. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档强反应/退回整理核心/开发核验.py`
66. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/开发核验.py`
67. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档待确认试价/开发核对.py`
68. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档末根新外沿/三轮检验.py`
69. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档启动从旧位外侧/开发检验.py`
70. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/带内旧位真实穿越/开发对照.py`
71. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/末轮实际触及/逐轮证据.py`
72. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/开发取证.py`
73. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮水平线可达/开发扫描.py`
74. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/行情核验.py`
75. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/剩余可达性.py`
76. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/取证.py`
77. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/在场试价.py`
78. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同带完整试价/开发取证.py`
79. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带扩展/有效域.py`
80. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带裁决/相同试价提名.py`
81. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/摆动独立提名.py`
82. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/开发验收.py`
83. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/分档对象消融/同组三轮核对.py`
84. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/55_旧库固定分母与DL逐例锁.py`
85. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定分母计分.py`
86. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/96_参考窗下三轮与全登记的包络.py`
87. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/实际门禁.py`
88. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/早窗取证.py`
89. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/同对象补轮.py`
90. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档.py`
91. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/取证.py`
92. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/穿越后恢复/开发验证.py`
93. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档已越旧位/开发对照.py`
94. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/候选窗检查.py`
95. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/低位试探与原平台/开发取证.py`
96. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较早已确认的实际穿价/开发取证.py`
97. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py`
98. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/当前段实际门禁.py`
99. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/跳空与同价计数.py`
100. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/研究库候选入口.py`
101. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/研究库候选入口.py`
102. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/研究库候选入口.py`
103. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/开市与重建退离.py`
104. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/研究库候选入口.py`
105. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/外沿重复内侧往返.py`
106. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/开发试价归属.py`
107. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/研究库候选入口.py`
108. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/较弱试价实体复核.py`
109. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/价位与启动整链.py`
110. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/开发事实.py`
111. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/研究库候选入口.py`
112. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/同价跨窗实际门禁.py`
113. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/接回整链.py`
114. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/开发取证-归属后.py`
115. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档-早窗证据.py`
116. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/空头门禁.py`
117. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/试价极值核对.py`
118. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/真实门禁上限/运行.py`
119. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/接回整链.py`
120. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/实际门禁.py`
121. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/收线未回缺口.py`
122. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/高位未收实际整链.py`
123. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/研究库候选入口.py`
124. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较近平台三轮退离/内部重选实际门禁.py`
125. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/研究库候选入口.py`
126. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/提名.py`
127. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/C否决复核/提名.py`
128. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末段推进尚未横住/规则.py`
129. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
130. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/规则.py`
131. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/行情证据.py`
132. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
133. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
134. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/开盘真实回访后再离开/行情证据.py`
135. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回层前回撤未破整理宽度/规则.py`
136. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
137. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
138. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/同层回撤后压缩/规则.py`
139. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
140. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两肩实体分位同向抬升/规则.py`
141. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两侧同层持续/规则.py`
142. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
143. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
144. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
145. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
146. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
147. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/新肩横住未收复旧层/规则.py`
148. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
149. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
150. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
151. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
152. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
153. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
154. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/判据.py`
155. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/判据.py`
156. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
157. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/判据.py`
158. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/双肩区间独立检验/肩部候选.py`
159. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/整段真实成交与留源/整段观察.py`
160. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
161. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
162. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/PT实访约束的整段/触带后收回.py`
163. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/双肩读数.py`
164. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/展示取证.py`
165. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
166. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
167. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
168. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/仅改SF观察截点.py`
169. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
170. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/跳空延续前的实体启动.py`
171. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/保留突破段的首根实体穿越.py`
172. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/同一价格区回踩后的再次启动.py`
173. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/已放行结构的后续再启动门禁.py`
174. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破回落确认单因素.py`
175. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破实体被连续收回.py`
176. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/旧结构耗尽后的首次完整收盘.py`
177. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/耗尽前完整交易日在新价层.py`
178. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/旧整理两端与连续释放.py`
179. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/持续运行是否已有反向摆动.py`
180. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/空头父窗排序单因素.py`
181. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/four.py`
182. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/selection.py`
183. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/relaunch.py`
184. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/break_gap.py`
185. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_gap.py`
186. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/drift.py`
187. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/wide_return.py`
188. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/adverse_gap.py`
189. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/short_pullback.py`
190. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/failed_push.py`
191. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_return.py`
192. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/early_gap.py`
193. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/two_sided.py`
194. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/consensus.py`
195. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/动能判级.py`
196. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/接回正式门禁.py`
197. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/120_独立反应全部可用价区的严格上限.py`

## Python 首次执行顺序（含动态加载）

3. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py`
4. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py`
5. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py`
6. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py`
7. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py`
8. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py`
9. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/试算.py`
77. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/同段边界.py`
82. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261203_600655复核/对照.py`
83. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py`
84. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续跌离.py`
85. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py`
86. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/归属.py`
87. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/结构验证.py`
173. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_品种库DL复核/复核.py`
180. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py`
181. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py`
182. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py`
183. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py`
184. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py`
185. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py`
186. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py`
187. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py`
188. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py`
189. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py`
190. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py`
191. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py`
192. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py`
193. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py`
194. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py`
195. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py`
196. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py`
197. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py`
198. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py`
199. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py`
200. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py`
201. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py`
202. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py`
203. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py`
204. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/训练取证.py`
205. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/全243条真实断层候选原行情验收.py`
206. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/本轮已验DL基线.py`
207. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/早收线同价带验收.py`
208. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/已验DL研究基线.py`
209. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口先破正式研究验收.py`
210. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口出区后的历史与当前.py`
211. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长外沿缺口真实入口.py`
212. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长外沿后的缺口承接.py`
213. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/收线右侧时间对照.py`
214. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/窗口对照输入.py`
215. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL模块独立评测/DL模块评测.py`
216. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/已验研究基线.py`
217. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/重启短窗候选.py`
218. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/穿远端收线候选.py`
219. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/重过原边候选.py`
220. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/原边重新收穿.py`
221. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/未获成交的试探回收.py`
222. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/收线的结构归属.py`
223. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/反向事件晚收线.py`
224. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/价格复现的起点排序.py`
225. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/__init__.py`
226. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/__config__.py`
227. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/version.py`
228. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_distributor_init.py`
229. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/packaging_version/version.py`
231. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/packaging_version/_structures.py`
232. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/__init__.py`
233. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_testutils.py`
235. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_ccallback.py`
236. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/__init__.py`
237. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_support_alternative_backends.py`
238. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_array_api.py`
241. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/__init__.py`
242. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/__init__.py`
243. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_helpers.py`
244. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_typing.py`
245. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/__init__.py`
246. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/_internal.py`
331. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_aliases.py`
332. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_aliases.py`
333. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_typing.py`
334. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_info.py`
335. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/linalg.py`
336. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_linalg.py`
337. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/fft.py`
338. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_fft.py`
339. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/__init__.py`
340. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_delegation.py`
341. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/__init__.py`
342. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_funcs.py`
343. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_at.py`
344. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/__init__.py`
345. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_compat.py`
346. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/_array_api_compat_vendor.py`
347. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_array_api_override.py`
348. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_sparse.py`
349. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_helpers.py`
350. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_typing.py`
351. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_lazy.py`
352. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/testing.py`
353. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_docscrape.py`
355. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ndimage_api.py`
356. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_filters.py`
357. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_util.py`
358. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ni_support.py`
359. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ni_docstrings.py`
360. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/doccer.py`
361. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_fourier.py`
362. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_interpolation.py`
363. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/__init__.py`
364. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_sf_error.py`
365. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/__init__.py`
366. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_misc.py`
367. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/blas.py`
368. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/lapack.py`
369. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_basic.py`
370. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp.py`
371. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_svd.py`
372. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_lu.py`
373. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_ldl.py`
374. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_cholesky.py`
375. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_qr.py`
376. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/deprecation.py`
377. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_qz.py`
378. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_schur.py`
379. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_polar.py`
380. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_matfuncs.py`
381. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_expm_frechet.py`
382. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_special_matrices.py`
383. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_solvers.py`
384. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_procrustes.py`
385. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_sketches.py`
386. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_cossin.py`
387. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp.py`
388. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_cholesky.py`
389. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_lu.py`
390. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_qr.py`
391. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_svd.py`
392. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_schur.py`
393. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/basic.py`
394. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/misc.py`
395. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/special_matrices.py`
396. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/matfuncs.py`
397. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_basic.py`
398. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_input_validation.py`
399. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_support_alternative_backends.py`
400. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_spfun_stats.py`
401. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_ufunc_tools.py`
402. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_logsumexp.py`
403. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_multiufuncs.py`
404. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_orthogonal.py`
405. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_ellip_harm.py`
406. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_lambertw.py`
407. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_spherical_bessel.py`
408. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/add_newdocs.py`
409. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/basic.py`
410. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/orthogonal.py`
411. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/specfun.py`
412. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/sf_error.py`
413. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/spfun_stats.py`
414. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_measurements.py`
415. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_morphology.py`
416. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_delegators.py`
417. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/filters.py`
418. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/fourier.py`
419. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/interpolation.py`
420. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/measurements.py`
421. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/morphology.py`
422. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/__init__.py`
423. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_optimize.py`
424. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/__init__.py`
425. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_base.py`
426. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_sputils.py`
427. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_matrix.py`
428. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_csr.py`
429. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_compressed.py`
430. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_data.py`
431. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_index.py`
432. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_csc.py`
433. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_lil.py`
434. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_dok.py`
435. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_coo.py`
436. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_dia.py`
437. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_bsr.py`
438. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_construct.py`
439. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_extract.py`
440. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_matrix_io.py`
441. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/base.py`
442. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/bsr.py`
443. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/compressed.py`
444. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/construct.py`
445. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/coo.py`
446. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csc.py`
447. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csr.py`
448. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/data.py`
449. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/dia.py`
450. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/dok.py`
451. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/extract.py`
452. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/lil.py`
453. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/sparsetools.py`
454. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/sputils.py`
455. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/__init__.py`
456. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/__init__.py`
457. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/iterative.py`
458. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_interface.py`
459. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/utils.py`
460. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/minres.py`
461. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lgmres.py`
462. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/_gcrotmk.py`
463. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lsqr.py`
464. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lsmr.py`
465. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/tfqmr.py`
466. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/__init__.py`
467. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/linsolve.py`
468. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/_add_newdocs.py`
469. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/__init__.py`
470. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/arpack/__init__.py`
471. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/arpack/arpack.py`
472. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/lobpcg/__init__.py`
473. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/lobpcg/lobpcg.py`
474. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/_svds.py`
475. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_svdp.py`
476. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_matfuncs.py`
477. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_expm_multiply.py`
478. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_onenormest.py`
479. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_norm.py`
480. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_funm_multiply_krylov.py`
481. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_special_sparse_arrays.py`
482. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/isolve.py`
483. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/dsolve.py`
484. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/interface.py`
485. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/eigen.py`
486. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/matfuncs.py`
487. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linesearch.py`
488. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_dcsrch.py`
489. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_numdiff.py`
490. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_differentiable_functions.py`
491. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_hessian_update_strategy.py`
492. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_minimize.py`
493. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_dogleg.py`
494. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion.py`
495. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_ncg.py`
496. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_krylov.py`
497. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trlib/__init__.py`
498. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_exact.py`
499. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/__init__.py`
500. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/minimize_trustregion_constr.py`
501. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_constraints.py`
502. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/equality_constrained_sqp.py`
503. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/projections.py`
504. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/qp_subproblem.py`
505. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/canonical_constraint.py`
506. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/tr_interior_point.py`
507. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/report.py`
508. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lbfgsb_py.py`
509. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_tnc.py`
510. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_cobyla_py.py`
511. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_cobyqa_py.py`
512. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_slsqp_py.py`
513. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_root.py`
514. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_minpack_py.py`
515. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/__init__.py`
516. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/least_squares.py`
517. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/trf.py`
518. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/common.py`
519. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/dogbox.py`
520. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/lsq_linear.py`
521. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/trf_linear.py`
522. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/bvls.py`
523. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_spectral.py`
524. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_nonlin.py`
525. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_root_scalar.py`
526. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_zeros_py.py`
527. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_nnls.py`
528. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_basinhopping.py`
529. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog.py`
530. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_highs.py`
531. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_highspy/__init__.py`
532. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_highspy/_highs_wrapper.py`
533. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_ip.py`
534. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_util.py`
535. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_remove_redundancy.py`
536. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/interpolative.py`
537. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/__init__.py`
538. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_basic.py`
539. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/uarray.py`
540. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_uarray/__init__.py`
541. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_uarray/_backend.py`
542. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_realtransforms.py`
543. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_fftlog.py`
544. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_fftlog_backend.py`
545. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_helper.py`
546. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/__init__.py`
547. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/basic.py`
548. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/helper.py`
549. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/realtransforms.py`
550. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_backend.py`
551. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_basic_backend.py`
552. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_realtransforms_backend.py`
553. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_simplex.py`
554. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_rs.py`
555. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_doc.py`
556. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_differentialevolution.py`
557. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_isotonic.py`
558. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo.py`
559. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/__init__.py`
560. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_kdtree.py`
561. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/distance.py`
562. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_spherical_voronoi.py`
563. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_plotutils.py`
564. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_procrustes.py`
565. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_geometric_slerp.py`
566. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/ckdtree.py`
567. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/kdtree.py`
568. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/qhull.py`
569. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/__init__.py`
570. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation.py`
571. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_xp.py`
572. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_groups.py`
573. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/__init__.py`
574. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/_codata.py`
575. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/_constants.py`
576. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/codata.py`
577. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/constants.py`
578. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rigid_transform.py`
579. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rigid_transform_xp.py`
580. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_spline.py`
581. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/rotation.py`
582. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/__init__.py`
583. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/_complex.py`
584. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/_vertex.py`
585. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_dual_annealing.py`
586. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_qap.py`
587. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_direct_py.py`
588. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_milp.py`
589. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/cobyla.py`
590. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/lbfgsb.py`
591. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/linesearch.py`
592. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/minpack.py`
593. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/minpack2.py`
594. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/moduleTNC.py`
595. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/nonlin.py`
596. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/optimize.py`
597. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/slsqp.py`
598. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/tnc.py`
599. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/zeros.py`
600. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/__init__.py`
601. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_config.py`
602. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/__check_build/__init__.py`
603. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_distributor_init.py`
604. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/base.py`
605. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/exceptions.py`
606. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/__init__.py`
607. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/metadata_routing.py`
608. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_metadata_requests.py`
609. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_bunch.py`
610. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_chunking.py`
611. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_param_validation.py`
612. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/validation.py`
613. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/__init__.py`
614. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_cloudpickle_wrapper.py`
615. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_multiprocessing_helpers.py`
616. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/__init__.py`
617. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/__init__.py`
618. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/_base.py`
619. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/__init__.py`
621. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/context.py`
623. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/process.py`
624. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/reduction.py`
625. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/_posix_reduction.py`
626. `/Users/stone/.local/share/zq-trade/gt173/packages/cloudpickle/__init__.py`
627. `/Users/stone/.local/share/zq-trade/gt173/packages/cloudpickle/cloudpickle.py`
629. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/reusable_executor.py`
630. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/process_executor.py`
631. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/queues.py`
632. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/utils.py`
633. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/initializers.py`
634. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/cloudpickle_wrapper.py`
635. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_parallel_backends.py`
636. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_utils.py`
638. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/executor.py`
639. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_memmapping_reducer.py`
640. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/backports.py`
641. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/disk.py`
642. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/resource_tracker.py`
643. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/stdlib_py314_resource_tracker.py`
646. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/spawn.py`
647. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle.py`
648. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/compressor.py`
649. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle_compat.py`
650. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle_utils.py`
651. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/pool.py`
652. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_store_backends.py`
653. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/logger.py`
654. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/hashing.py`
655. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/memory.py`
656. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/func_inspect.py`
657. `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/parallel.py`
658. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/__init__.py`
659. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dependencies.py`
660. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_exceptions.py`
661. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dtypes.py`
662. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_utils.py`
663. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_enum.py`
664. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_typing_compat.py`
665. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/exceptions.py`
666. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/selectors.py`
667. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_expression_parsing.py`
668. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr.py`
669. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_cat.py`
670. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_constants.py`
671. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_dt.py`
672. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_list.py`
673. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_name.py`
674. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_str.py`
675. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_struct.py`
676. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/translate.py`
677. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/plugins.py`
678. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/__init__.py`
679. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/dataframe.py`
680. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/typing.py`
681. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_translate.py`
682. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/expr.py`
683. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/any_namespace.py`
684. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/column.py`
685. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/group_by.py`
686. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/namespace.py`
687. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/selectors.py`
688. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/series.py`
689. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/window.py`
690. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_typing.py`
691. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_native.py`
692. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dataframe.py`
693. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/functions.py`
694. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/schema.py`
695. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series.py`
696. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_cat.py`
697. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/typing.py`
698. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_dt.py`
699. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_list.py`
700. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_str.py`
701. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_struct.py`
702. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/__init__.py`
703. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/__init__.py`
704. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/dependencies.py`
705. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/dtypes.py`
706. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/_dtypes.py`
707. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/selectors.py`
708. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/typing.py`
709. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/__init__.py`
710. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/dependencies.py`
711. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/dtypes.py`
712. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/selectors.py`
713. `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/typing.py`
714. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_array_api.py`
715. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/__init__.py`
716. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/__init__.py`
717. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/__init__.py`
718. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_helpers.py`
719. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_typing.py`
720. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/__init__.py`
721. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/testing/__init__.py`
722. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/testing/_testing.py`
723. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/__init__.py`
724. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_compat.py`
725. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_array_api_compat_vendor.py`
726. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_helpers.py`
727. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_typing.py`
728. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/__init__.py`
729. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_creation.py`
730. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_at.py`
731. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_elementwise.py`
732. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_inspection.py`
733. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_indexing.py`
734. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_linalg.py`
735. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_manipulation.py`
736. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_searching.py`
737. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_set.py`
738. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_sorting.py`
739. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_statistical.py`
740. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_creation.py`
741. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_elementwise.py`
742. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_indexing.py`
743. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lazy.py`
744. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_linalg.py`
745. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_manipulation.py`
746. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_searching.py`
747. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_set.py`
748. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_sorting.py`
749. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_statistical.py`
750. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/__init__.py`
751. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/_internal.py`
752. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_aliases.py`
753. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_aliases.py`
754. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_typing.py`
755. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_info.py`
756. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/linalg.py`
757. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_linalg.py`
758. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/fft.py`
759. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_fft.py`
760. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_dataframe.py`
761. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/fixes.py`
762. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/__init__.py`
763. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_warnings_errors.py`
764. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_stats_py.py`
765. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/elementwise.py`
766. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_elementwise.py`
767. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_bracket.py`
768. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_elementwise_iterative_method.py`
769. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_chandrupatla.py`
770. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/distributions.py`
771. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distn_infrastructure.py`
772. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distr_params.py`
773. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/__init__.py`
774. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quadrature.py`
775. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_odepack_py.py`
776. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quadpack_py.py`
777. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ode.py`
778. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_bvp.py`
779. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/__init__.py`
780. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/ivp.py`
781. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/bdf.py`
782. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/common.py`
783. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/base.py`
784. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/radau.py`
785. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/rk.py`
786. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/dop853_coefficients.py`
787. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/lsoda.py`
788. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quad_vec.py`
789. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_tanhsinh.py`
790. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_cubature.py`
791. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/__init__.py`
792. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_base.py`
793. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_genz_malik.py`
794. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_gauss_kronrod.py`
795. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_gauss_legendre.py`
796. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_lebedev.py`
797. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/dop.py`
798. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/lsoda.py`
799. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/vode.py`
800. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/odepack.py`
801. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/quadpack.py`
802. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_finite_differences.py`
803. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_constants.py`
804. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_censored_data.py`
805. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_continuous_distns.py`
806. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/__init__.py`
807. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_interpolate.py`
808. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_py.py`
809. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_impl.py`
810. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_bsplines.py`
811. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_polyint.py`
812. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack2.py`
813. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbf.py`
814. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp.py`
815. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_np.py`
816. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_common.py`
817. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_xp.py`
818. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_cubic.py`
819. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_ndgriddata.py`
820. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_repro.py`
821. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_pade.py`
822. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rgi.py`
823. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_ndbspline.py`
824. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_bary_rational.py`
825. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/fitpack.py`
826. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/fitpack2.py`
827. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/interpolate.py`
828. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/ndgriddata.py`
829. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/polyint.py`
830. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/rbf.py`
831. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/interpnd.py`
832. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_tukeylambda_stats.py`
833. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_ksstats.py`
834. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_discrete_distns.py`
835. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_levy_stable/__init__.py`
836. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_entropy.py`
837. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_axis_nan_policy.py`
838. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mstats_basic.py`
839. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_bunch.py`
840. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_stats_mstats_common.py`
841. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_resampling.py`
842. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_common.py`
843. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_binomtest.py`
844. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_quantile.py`
845. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_variation.py`
846. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_morestats.py`
847. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_wilcoxon.py`
848. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_hypotests.py`
849. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_fit.py`
850. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/contingency.py`
851. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_relative_risk.py`
852. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_crosstab.py`
853. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_odds_ratio.py`
854. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_multicomp.py`
855. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_qmc.py`
856. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/__init__.py`
857. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/_laplacian.py`
858. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/_validation.py`
859. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_binned_statistic.py`
860. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_kde.py`
861. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_multivariate.py`
862. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_covariance.py`
863. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_rcont/__init__.py`
864. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_qmvnt.py`
865. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats.py`
866. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mstats_extras.py`
867. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/qmc.py`
868. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_page_trend_test.py`
869. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mannwhitneyu.py`
870. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_bws_test.py`
871. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_sensitivity_analysis.py`
872. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_survival.py`
873. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distribution_infrastructure.py`
874. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_probability_distribution.py`
875. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_new_distributions.py`
876. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mgc.py`
877. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_correlation.py`
878. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/biasedurn.py`
879. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/kde.py`
880. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/morestats.py`
881. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats_basic.py`
882. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats_extras.py`
883. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mvn.py`
884. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/stats.py`
1158. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/__init__.py`
1159. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/version.py`
1160. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/_structures.py`
1161. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/parallel.py`
1162. `/Users/stone/.local/share/zq-trade/gt173/packages/threadpoolctl.py`
1168. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_tags.py`
1169. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_indexing.py`
1170. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/extmath.py`
1171. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/deprecation.py`
1172. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/sparsefuncs.py`
1173. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_mask.py`
1174. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_missing.py`
1175. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_sparse.py`
1176. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/__init__.py`
1177. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/base.py`
1178. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/estimator.py`
1181. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/features.py`
1182. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/class_weight.py`
1183. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/discovery.py`
1184. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/fitted_attributes.py`
1185. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/common.py`
1186. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_numpydoc/docscrape.py`
1187. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/params.py`
1188. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_set_output.py`
1189. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_available_if.py`
1190. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_show_versions.py`
1191. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/__init__.py`
1192. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_classification_threshold.py`
1193. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/__init__.py`
1194. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/__init__.py`
1195. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_bicluster.py`
1196. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_supervised.py`
1197. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/multiclass.py`
1198. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_unique.py`
1199. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_unsupervised.py`
1200. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/pairwise.py`
1201. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_pairwise_distances_reduction/__init__.py`
1202. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_pairwise_distances_reduction/_dispatcher.py`
1203. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/__init__.py`
1204. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_data.py`
1205. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/__init__.py`
1206. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_base.py`
1207. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_callback_context.py`
1208. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_callback_support.py`
1209. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_progressbar.py`
1210. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_transport.py`
1211. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_optional_dependencies.py`
1267. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_scoring_monitor.py`
1268. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_encoders.py`
1269. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_encode.py`
1270. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_discretization.py`
1271. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/stats.py`
1272. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_function_transformer.py`
1273. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/metaestimators.py`
1274. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_label.py`
1275. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_polynomial.py`
1276. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_target_encoder.py`
1277. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_classification.py`
1278. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/__init__.py`
1279. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/confusion_matrix.py`
1280. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_plotting.py`
1281. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_response.py`
1282. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/det_curve.py`
1283. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_ranking.py`
1284. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_base.py`
1285. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/precision_recall_curve.py`
1286. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/regression.py`
1287. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/roc_curve.py`
1288. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_regression.py`
1289. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_scorer.py`
1290. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_split.py`
1291. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_plot.py`
1292. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_validation.py`
1293. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_search.py`
1294. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/random.py`
1295. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗与判级/否决价区分离预检.py`
1296. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗与判级/固定点判级拆解.py`
1297. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同入口窗/同入口窗对照.py`
1298. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/本轮验收基线.py`
1299. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/收盘换层门禁.py`
1300. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/同向推进的第九十根.py`
1301. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/左端先止跌.py`
1302. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/分段估算独立根数.py`
1303. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/重复低沿与有效上沿.py`
1304. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/提前收线的低沿证据.py`
1305. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/本轮基线.py`
1306. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/回访保留独立释放.py`
1307. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/久离后回访实际门禁.py`
1308. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/久离后回访.py`
1309. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/往返开发对照.py`
1310. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/整段起点选择.py`
1311. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/起点前后配对.py`
1312. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/__init__.py`
1313. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_bagging.py`
1314. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_base.py`
1315. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_user_interface.py`
1317. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_bootstrap.py`
1318. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/__init__.py`
1319. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_classes.py`
1320. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/__init__.py`
1321. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_base.py`
1322. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_classification.py`
1323. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_graph.py`
1324. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_unsupervised.py`
1325. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_kde.py`
1326. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_lof.py`
1327. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_nca.py`
1328. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/__init__.py`
1329. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_dict_learning.py`
1330. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/__init__.py`
1331. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_base.py`
1332. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_bayes.py`
1333. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_coordinate_descent.py`
1334. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/__init__.py`
1335. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/glm.py`
1336. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/__init__.py`
1337. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/loss.py`
1338. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/link.py`
1339. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/_newton_solver.py`
1340. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_linear_loss.py`
1341. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/optimize.py`
1342. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_huber.py`
1343. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_least_angle.py`
1344. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_logistic.py`
1345. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_sag.py`
1346. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/__init__.py`
1347. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_bounds.py`
1348. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_classes.py`
1349. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_base.py`
1350. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_omp.py`
1351. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_passive_aggressive.py`
1352. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_stochastic_gradient.py`
1353. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_perceptron.py`
1354. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_quantile.py`
1355. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_ransac.py`
1356. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_ridge.py`
1357. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_theil_sen.py`
1358. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_factor_analysis.py`
1359. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_fastica.py`
1360. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_incremental_pca.py`
1361. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_base.py`
1362. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_kernel_pca.py`
1363. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_arpack.py`
1364. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_lda.py`
1365. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_nmf.py`
1366. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_pca.py`
1367. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_sparse_pca.py`
1368. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_truncated_svd.py`
1369. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_nearest_centroid.py`
1370. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/discriminant_analysis.py`
1371. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/__init__.py`
1372. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_elliptic_envelope.py`
1373. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_robust_covariance.py`
1374. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_empirical_covariance.py`
1375. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_graph_lasso.py`
1376. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_shrunk_covariance.py`
1377. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_regression.py`
1378. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_export.py`
1379. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_reingold_tilford.py`
1380. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_forest.py`
1381. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_gb.py`
1382. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/dummy.py`
1383. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/__init__.py`
1384. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/gradient_boosting.py`
1385. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/__init__.py`
1386. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/_column_transformer.py`
1387. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/pipeline.py`
1388. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/_target.py`
1389. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/binning.py`
1390. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/grower.py`
1391. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/predictor.py`
1392. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_iforest.py`
1393. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_stacking.py`
1394. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_voting.py`
1395. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_weight_boosting.py`
1396. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/冻结评测.py`
1397. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/第九十根直接监督.py`
1398. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/足长共识验收.py`
1399. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/往返证据.py`
1400. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/跳空前未重建收线.py`
1401. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/同段首破收线.py`
1402. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/跳过旧沿的回访.py`
1403. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/双缺口隔断.py`
1404. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/缺口与实体价层.py`
1405. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/足长往返成对.py`
1406. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/宽窗初段实质回访.py`
1407. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/位移后同一宽窗.py`
1408. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/单根收盘换层.py`
1409. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/新成交层门禁.py`
1410. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL原始窗/转折前不计入后段.py`
1411. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/研究行情入口.py`
1412. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/候选行情入口.py`
1413. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/候选入口.py`
1414. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/整理否决.py`
1415. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/层间证据.py`
1416. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/同段换层候选.py`
1417. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/价区缺失核对.py`
1418. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/成交地板换层.py`
1419. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/__init__.py`
1420. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/facts.py`
1421. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/contracts.py`
1422. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_event_locator.py`
1423. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/outer_close_clock.py`
1424. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_reclaim.py`
1425. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_break_retest.py`
1426. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/terminal_launch.py`
1427. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/成交分段候选.py`
1428. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/成交分段对照.py`
1429. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同价正反初判/同价配对的九十根初判.py`
1430. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL原始门禁取证/实价否决链追踪.py`
1431. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/两次被拒的启动外沿.py`
1432. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/成交中心的留存.py`
1433. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/连续两次远端破位.py`
1434. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/段落事件账本.py`
1435. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/连续成交层的上界.py`
1436. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同价正反初判/真实九十根初判候选.py`
1437. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑冻结补证复算.py`
1438. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/完整成交越界解除旧支撑.py`
1439. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑对侧仍在范围内.py`
1440. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑是否持续在场.py`
1441. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/九十根前已经发生完整回摆.py`
1442. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/回摆短端候选.py`
1443. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/整理端点的回摆动力.py`
1444. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/试探回收入口候选.py`
1445. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/双破位新段接入.py`
1446. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/前段占据再破位.py`
1447. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/独立破位后的新段接入.py`
1448. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/短窗上界接入.py`
1449. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/原成交与后段归属.py`
1450. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/保留九十根只换左侧行情.py`
1451. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_entry_events.py`
1452. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/外沿破后重过旧价.py`
1453. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/双边接续放行.py`
1454. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/远端重启局部窗口.py`
1455. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/二次释放窗上界.py`
1456. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗改判溯源/主窗分歧逐层取证.py`
1457. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗换区候选.py`
1458. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗口取证.py`
1459. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL缺口内新台/空档新台候选.py`
1460. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL缺口内新台/旧空档中的新成交.py`
1461. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/足长新图抽样.py`
1462. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/跨九十根对照抽样.py`
1463. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/缺口两侧结构抽样.py`
1464. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗基准冷算.py`
1465. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/短台两次换区.py`
1466. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗训练对照.py`
1467. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL回区双侧/跨九十根的双边时序.py`
1468. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/早期DL入力取证.py`
1469. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_feature_scope.py`
1470. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/尾段形态初判候选.py`
1471. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/形态输入单因素.py`
1472. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/旧突破候选回归验收.py`
1473. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/旧突破首次失守候选.py`
1474. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口重新跨轨之前的完整事件.py`
1475. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同价带先破与重复确认.py`
1476. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交日否决的同段稳定性.py`
1477. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/早收线同价带实际重算.py`
1478. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点真实自动候选.py`
1479. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点整理归属.py`
1480. `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/isotonic.py`
1481. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/独立根数回归留出.py`
1482. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段先后足长真实入参.py`
1483. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/新来源实际森林入参.py`
1484. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/完整窗口介入.py`
1485. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/新旧均衡分段单因素.py`
1486. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/不同尺度回归价区.py`
1487. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/推进与真实归还.py`
1488. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/价区成交量分布单因素.py`
1489. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点全训练校准.py`
1490. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/往返特征分来源评分边界.py`
1491. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交往返与旧窗可信边界候选.py`
1492. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同向已释放短窗上界候选.py`
1493. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/前次释放与当前分段.py`
1494. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交价位往返路径.py`
1495. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/九十根前已成交新段保护.py`
1496. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/四窗同起价持续回访候选.py`
1497. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/实际独立换层贯穿两个判级点.py`
1498. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史首破人工与自动验收.py`
1499. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/另源备用窗真实断层候选验收.py`
1500. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次首收另源候选验收.py`
1501. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次释放首收完整复算.py`
1502. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/重复试边后同次释放首收.py`
1503. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次首收另源行情抽样.py`
1504. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史已收时段抽样.py`
1505. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/整理归属新图备选.py`
1506. `/Users/stone/Code/github/stone0090/zq-trade/web/__init__.py`
1507. `/Users/stone/Code/github/stone0090/zq-trade/web/services/__init__.py`
1508. `/Users/stone/Code/github/stone0090/zq-trade/web/services/normal_quotes.py`
1509. `/Users/stone/Code/github/stone0090/zq-trade/web/config.py`
1510. `/Users/stone/Code/github/stone0090/zq-trade/web/services/opportunity_horizon.py`
1511. `/Users/stone/Code/github/stone0090/zq-trade/web/services/market_clock.py`
1512. `/Users/stone/Code/github/stone0090/zq-trade/web/services/research_quotes.py`
1513. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史自动终判队列.py`
1514. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/两次独立成交区的分界.py`
1515. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段归属区间监督.py`
1516. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史终判市场方向补足.py`
1517. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史旧价回返独立抽样.py`
1518. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/回到早中晚实价时保留旧整理.py`
1519. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/晚段换层用独立裸图核验.py`
1520. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/原自动终判与独立整理冲突补图.py`
1521. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史足长收敛真实自动入口.py`
1522. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长收敛历史原图抽样.py`
1523. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史首破选点补证抽样.py`
1524. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/原宽区回摆后的逐步收敛.py`
1525. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/回访之间有独立实体换区.py`
1526. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/跨期回访间另有完整运行.py`
1527. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段起点新来源实际输入.py`
1528. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史回旧层与真换层读数.py`
1529. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/首收待推进的原筛.py`
1530. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/首根备用窗跨时段独立抽样.py`
1531. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/备用窗到行情首根的独立补图.py`
1532. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/截窗左缘前真实独立换层.py`
1533. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_entry_benchmark.py`
1534. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/evaluate_v3_frozen.py`
1535. `/Users/stone/Code/github/stone0090/zq-trade/core/__init__.py`
1536. `/Users/stone/Code/github/stone0090/zq-trade/core/data/__init__.py`
1537. `/Users/stone/Code/github/stone0090/zq-trade/core/data/fetcher.py`
1545. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/__init__.py`
1546. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/scorer.py`
1547. `/Users/stone/Code/github/stone0090/zq-trade/core/types.py`
1548. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/structure.py`
1549. `/Users/stone/Code/github/stone0090/zq-trade/core/utils/__init__.py`
1550. `/Users/stone/Code/github/stone0090/zq-trade/core/utils/helpers.py`
1551. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/platform.py`
1552. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/contour.py`
1553. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/squeeze.py`
1554. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/momentum.py`
1555. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/release.py`
1556. `/Users/stone/Code/github/stone0090/zq-trade/core/serializer.py`
1557. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3.py`
1558. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_runtime.py`
1559. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_context.py`
1560. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_momentum.py`
1561. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_release.py`
1562. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_platform.py`
1563. `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/structure_cycles.py`
1564. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_structure.py`
1565. `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_terminal.py`
1566. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/独立换层两段同证据固定验收.py`
1567. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/prior_worker.py`
1568. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/正式行情入口.py`
1569. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/正式行情入口.py`
1570. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/正式行情入口.py`
1571. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/旧价层与箱内试位.py`
1572. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/父窗首次实体穿越.py`
1573. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/完整父窗运行入口.py`
1574. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/行情入口.py`
1575. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/行情入口.py`
1576. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/行情入口.py`
1577. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/行情入口.py`
1578. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/行情入口.py`
1579. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-新肩收复核验/行情入口.py`
1580. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-末段双窗推进/行情入口.py`
1581. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-实体分位/行情入口.py`
1582. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回撤宽度与压缩/行情入口.py`
1583. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-成交层回访/行情入口.py`
1584. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回层锁定/行情入口.py`
1585. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-落底与推进/行情入口.py`
1586. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-轮廓证据/行情入口.py`
1587. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/独立运行.py`
1588. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/行情入口.py`
1589. `/Users/stone/Code/github/stone0090/zq-trade/scripts/gt_rating_173.py`
1590. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/固定入口试验.py`
1591. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py`
1592. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/market_runtime.py`
1593. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/原始行情推理.py`
1594. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/研究范围.py`
1595. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/gt_development_scope.py`
1596. `/Users/stone/Code/github/stone0090/zq-trade/web/services/gt_holdout.py`
1597. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核重复起算新收线的全链实际分级.py`
1598. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核末根未过九十根外沿的真实下游.py`
1599. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/累计推进父窗确认的真实下游.py`
1600. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核对换选后的真实下游.py`
1601. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核验自动DL.py`
1602. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL所有足长窗与实际第九十根分开核验/市场输入的联合核验与自动回执.py`
1603. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL所有足长窗与实际第九十根分开核验/第九十根和足长窗的联合否决.py`
1604. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL按交易日的成交量与下跌来路/同窗各交易日的层位对照.py`
1605. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL核对实际撑过九十根的区间/实际计数窗归属.py`
1606. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/形态与数值同源正反对照.py`
1607. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_partial.py`
1608. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_observation.py`
1609. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/__init__.py`
1610. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_support_alternative_backends.py`
1611. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_signal_api.py`
1612. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/__init__.py`
1613. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/_windows.py`
1614. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/windows.py`
1615. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_waveforms.py`
1616. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_max_len_seq.py`
1617. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_upfirdn.py`
1618. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_spline_filters.py`
1619. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_signaltools.py`
1620. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_ltisys.py`
1621. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_filter_design.py`
1622. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_arraytools.py`
1623. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_polyutils.py`
1624. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_lti_conversion.py`
1625. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_fir_filter_design.py`
1626. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_savitzky_golay.py`
1627. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_spectral_py.py`
1628. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_short_time_fft.py`
1629. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_peak_finding.py`
1630. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_wavelets.py`
1631. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_czt.py`
1632. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_whittaker.py`
1633. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_delegators.py`
1634. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/bsplines.py`
1635. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/filter_design.py`
1636. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/fir_filter_design.py`
1637. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/lti_conversion.py`
1638. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/ltisys.py`
1639. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/spectral.py`
1640. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/signaltools.py`
1641. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/waveforms.py`
1642. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/wavelets.py`
1643. `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/spline.py`
1644. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk.py`
1645. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_posthead.py`
1646. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_saved_candidate.py`
1647. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/audit.py`
1648. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_prelaunch.py`
1649. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_witness_market_replay.py`
1650. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_adverse_gap_evidence.py`
1651. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_bound_excursion_replay.py`
1652. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_diagnostic.py`
1653. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_excursion_band_rank.py`
1654. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_parent_excursions.py`
1655. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_onset_rank.py`
1656. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_parent_trial.py`
1657. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_candidate_replay.py`
1658. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_eligibility.py`
1659. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_close_transition.py`
1660. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_recovery_quality.py`
1661. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_gap_market_replay.py`
1662. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_momentum_market_replay.py`
1663. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_conditional_market_replay.py`
1664. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_boundary_replay.py`
1665. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_joint_replay.py`
1666. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_attention_confidence.py`
1667. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_observation_path.py`
1668. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_terminal_span.py`
1669. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_ninetieth_bar.py`
1670. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_conditional_watch.py`
1671. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_break_and_reclaim.py`
1672. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_momentum_bodies.py`
1673. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_stop_replay.py`
1674. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_shoulder_waveform.py`
1675. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_nested_pt_supervision.py`
1676. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_upper_edge_witness.py`
1677. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_close_path.py`
1678. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_head_center_shift.py`
1679. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_pt_reactions.py`
1680. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_pool.py`
1681. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime.py`
1682. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_grade.py`
1683. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/穿带后的反弹归属.py`
1684. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/时序与整例核对.py`
1685. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/逐次确认.py`
1686. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_早次穿出后返回旧价带/回踩事件.py`
1687. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL第一次止跌与反弹的顺序/事件核查.py`
1688. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_context_roles.py`
1689. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_same_band_bridge.py`
1690. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_preserved_veto.py`
1691. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v10.py`
1692. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_reaction_price_tie.py`
1693. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_parent_span.py`
1694. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_numeric.py`
1695. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_candidates.py`
1696. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_retained_body.py`
1697. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_retained_witness.py`
1698. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_policy.py`
1699. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_witness_binding.py`
1700. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/entry_assessment.py`
1701. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v4.py`
1702. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v3.py`
1703. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v2.py`
1704. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/retained_trial_runtime.py`
1705. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_candidates_runtime.py`
1706. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v8.py`
1707. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v7.py`
1708. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v6.py`
1709. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v5.py`
1710. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_shallow_runtime.py`
1711. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_c_runtime.py`
1712. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_c_evidence.py`
1713. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_ab_partial_runtime.py`
1714. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_measured_gate.py`
1715. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_reaction_price_tie_benchmark.py`
1716. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v9.py`
1717. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/locator_relative.py`
1718. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_parent_span_benchmark.py`
1719. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_ab_market_retention.py`
1720. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY同次启动的价带与整理后两次反向收线/相邻试价的市场模块.py`
1721. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/末根机会_早次准备反向失守后回到原区间/原准备失守与末根收复.py`
1722. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_回踩再创新高与未触发后反向跳离/两个动作的市场角色.py`
1723. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/正确入口下同时校正PT与LK初判的真实可达性/正确入口的双项条件运行.py`
1724. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/复核实际动能调用及末根分组.py`
1725. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/单根已越价位研究入口.py`
1726. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/已越报价与收盘回吐.py`
1727. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_market_input.py`
1728. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/同一入口的联合研究推理.py`
1729. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/同模板复核研究入口.py`
1730. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/原等级覆盖与共识配对.py`
1731. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/方向确认研究入口.py`
1732. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/同根方向及越界确认.py`
1733. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/初排名与同次启动.py`
1734. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/同段次根选择与逐例计分.py`
1735. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/同侧退回研究入口.py`
1736. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/旧区外往返研究入口.py`
1737. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_早次穿出后返回旧价带/clock_return_runtime.py`
1738. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT两次未及以前的同段测试/pt_membership_runtime.py`
1739. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_内沿与外侧旧高的两道障碍/outer_clock.py`
1740. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/pt_return_retest.py`
1741. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/完整离带.py`
1742. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/pt_market_departure.py`
1743. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_episodes.py`
1744. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt.py`
1745. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT旧反应在所选价带越线后的有效性/pt_selected_band_reset.py`
1746. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v14.py`
1747. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_cohort_coverage.py`
1748. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v12.py`
1749. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v11.py`
1750. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v13.py`
1751. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_classifier.py`
1752. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty.py`
1753. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_feature_scope_benchmark.py`
1754. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_departure_cutoff_benchmark.py`
1755. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_departure_cutoff.py`
1756. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT两次未及以前的同段测试/pt_membership_market.py`
1757. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/旧区外返回.py`
1758. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_market_pool.py`
1759. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_固定所选收线比较双向/同根方向.py`
1760. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_对称化方向评分/核验方向对称评分.py`
1761. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_否决与继续的候选监督/冻结配对.py`
1762. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/价位对齐的轮廓比较.py`
1763. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_anchor.py`
1764. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_pairwise.py`
1765. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_selection.py`
1766. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_recurrence.py`
1767. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_legacy_parent_choice.py`
1768. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_stage_trial.py`
1769. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_prior_release.py`
1770. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_adjustment.py`
1771. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/复算受影响依赖.py`
1772. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/两个模块配对.py`
1773. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/方向确认真实依赖核对.py`
1774. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/触价保护支线独立核验.py`
1775. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL以已有父窗排序选同段比较点/先筛位置再取首选.py`
1776. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL以已有父窗排序选同段比较点/比较排序与全池.py`
1777. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/左试价来路低点与第九十根归属.py`
1778. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从150版接续的行情选点与DL模块.py`
1779. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/第二根回落后第三根能否成为独立收线.py`
1780. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从后次开盘价回溯完整的价外往返.py`
1781. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/短暂回到报价内后是否仍属早次突破.py`
1782. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/把合并后的早次突破与旧收盘外沿及本次回试对齐.py`
1783. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/独立核跨九十根同价试探到当前收线.py`
1784. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同价试探间隔能否容下九十根独立窗口.py`
1785. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/纯行情整链.py`
1786. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/市场选点前半段.py`
1787. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/比较全收线候选.py`
1788. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证跨日无实体的时点.py`
1789. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证两次突破之间的新层根数.py`
1790. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/检查较晚突破后的新价回测.py`
1791. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_反向候选能否收复前一次启动/启动逆侧的逐根核对.py`
1792. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK同来源模板同时贴合整段与局部/同来源两种选例与冻结行情票.py`
1793. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/同次启动共同选点.py`
1794. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从候选收线反推整理末根.py`
1795. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从整理末根逐次判断停止时点.py`
1796. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/将行情累计状态还原为逐根概率.py`
1797. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/整图定位整理末根与评估收线.py`
1798. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/用整张图的前后状态定位评级时点.py`
1799. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/入口按相对报价的成交方式分工.py`
1800. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/其余行情选点.py`
1801. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/按持续位移定位冻结历史动作.py`
1802. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/推进确认收线与既有父窗外沿.py`
1803. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证首次启动的三根判定收线.py`
1804. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/后续反向前核早动作的顺向收线.py`
1805. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/较晚整根跳过原反应窗的外沿.py`
1806. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/DL阶段162例的行情入口.py`
1807. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同次启动先后穿过两道足长报价.py`
1808. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一价位持续试探的历史实价与机选窗对照.py`
1809. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从四个机器窗估算整理根数区间.py`
1810. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/第一次影试与后续收过外沿的动作归属.py`
1811. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧外沿在当前之前或之后的首次实体突破.py`
1812. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/固定候选至95阶段的入口与DL.py`
1813. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/固定候选中完整突破与冻结末端的对照.py`
1814. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核验162例阶段目标与逐层实绩.py`
1815. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/未越同价前的独立回试是否完成.py`
1816. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一未越报价前的首次推进与末根.py`
1817. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧区间双侧穿越与随后跳离的候选排序.py`
1818. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧突破区间在末根首次完全失守.py`
1819. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧报价突破后穿过整段高低再失守.py`
1820. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/基于固定入口的独立选点评分.py`
1821. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/两次突破间的回试是否守住原起动实体.py`
1822. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/启动后整理仍在随后单根内的末点评估.py`
1823. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/前根已穿旧极值与末根仅影试的方向.py`
1824. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/末根连续影试区间外沿后仍收回.py`
1825. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/九十根边界仍是原走势还是已反收.py`
1826. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定行情入口的六维输出.py`
1827. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核短窗起点的两次收盘与来路交易区间.py`
1828. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一结构多处截止学习共同起点.py`
1829. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/保持登记长短比例再学习共同起点.py`
1830. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/核对同启动选点.py`
1831. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/未完成外沿试探的研究入口.py`
1832. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/跨九十根同价往返的行情构件.py`
1833. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/从完整摆动提名中排前三个起点.py`
1834. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/已完成摆动归属.py`
1835. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/同区往返的源外技术验证.py`
1836. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/宽窄窗各自是否完成本次压力的往返.py`
1837. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/确认两次真实测试能否跨满九十根.py`
1838. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/未完成回落的当前外沿测试与过去动作.py`
1839. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/检验版本封存.py`
1840. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定分母计分.py`
1841. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/按当次两次实际退离幅度核前一摆.py`
1842. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/旧层脱离到当前新价位的最大根数.py`
1843. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/公共入口_收线验证/held_outer_clock_revisited.py`
1844. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/公共入口_收线验证/held_outer_clock.py`
1845. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v57.py`
1846. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v55.py`
1847. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v54.py`
1848. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v49.py`
1849. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v45.py`
1850. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v42.py`
1851. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/detached_range.py`
1852. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/fresh_balance.py`
1853. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v37.py`
1854. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v26.py`
1855. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v25.py`
1856. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v22.py`
1857. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/confirmed_displacement.py`
1858. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/band_paths.py`
1859. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_ranges.py`
1860. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/level_bands_history.py`
1861. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_visits_history.py`
1862. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v10.py`
1863. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v9.py`
1864. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v8.py`
1865. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/level_bands.py`
1866. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_visits.py`
1867. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v7.py`
1868. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v5.py`
1869. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v4.py`
1870. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v3.py`
1871. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v23.py`
1872. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/counted_membership.py`
1873. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/range_continuity.py`
1874. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v20.py`
1875. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v11.py`
1876. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/price_layer.py`
1877. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v15.py`
1878. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v13.py`
1879. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v14.py`
1880. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/impulse_terminal.py`
1881. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/outer_launch_protected.py`
1882. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v51.py`
1883. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v48.py`
1884. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_pending_relative.py`
1885. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/first_gapped_swing.py`
1886. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_break.py`
1887. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/resumption_outer.py`
1888. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/choose_held_impulse.py`
1889. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/earlier_stronger_departure.py`
1890. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/pending_after_full_reset.py`
1891. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/terminal_pullback_side.py`
1892. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/prepared_before_dislocation.py`
1893. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/short_balance_grade.py`
1894. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/forward_displacement.py`
1895. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/pending_edge_side.py`
1896. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/accepted_short_balance_clock.py`
1897. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/connected_old_box.py`
1898. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/failed_spike_pending.py`
1899. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/gap_is_continuation.py`
1900. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/rejected_launch_pending.py`
1901. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/weak_terminal_followthrough.py`
1902. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/窗口接入.py`
1903. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/只移触价内沿/开发取证.py`
1904. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档强反应/退回整理核心/开发核验.py`
1905. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/开发核验.py`
1906. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档待确认试价/开发核对.py`
1907. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档末根新外沿/三轮检验.py`
1908. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档启动从旧位外侧/开发检验.py`
1909. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/带内旧位真实穿越/开发对照.py`
1910. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/末轮实际触及/逐轮证据.py`
1911. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/开发取证.py`
1912. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮水平线可达/开发扫描.py`
1913. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/行情核验.py`
1914. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/剩余可达性.py`
1915. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/取证.py`
1916. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/在场试价.py`
1917. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同带完整试价/开发取证.py`
1918. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带扩展/有效域.py`
1919. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带裁决/相同试价提名.py`
1920. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/摆动独立提名.py`
1921. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/开发验收.py`
1922. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/分档对象消融/同组三轮核对.py`
1923. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/55_旧库固定分母与DL逐例锁.py`
1924. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/52_两批封存与研究范围复核.py`
1925. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/07_启用研究范围.py`
1926. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/06_官方基线.py`
1927. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/96_参考窗下三轮与全登记的包络.py`
1928. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/88_PT候选价与试价可达诊断.py`
1929. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/87_扩围验收独立试价.py`
1930. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/80_PT价带与具名反应同时验收.py`
1931. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/72_独立窗交接模块验收.py`
1932. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/70_嵌套窗交叉证据.py`
1933. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/65_正式位置的候选窗与PT预算.py`
1934. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/53_已证进带归属单因素.py`
1935. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/50_PT响应时序验证.py`
1936. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/29_合并证据候选.py`
1937. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/10_排序单因素.py`
1938. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/09_首轮选线单因素.py`
1939. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/08_登记PT参考.py`
1940. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_horizontal_line.py`
1941. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/28_首次进带方向.py`
1942. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/27_报价精度单因素.py`
1943. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/18_触价代表先核收盘.py`
1944. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/17_同组反应代表.py`
1945. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/13_首触价单因素.py`
1946. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_reaction_stream.py`
1947. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_component.py`
1948. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_module.py`
1949. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_quote_units.py`
1950. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_check.py`
1951. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_market_pool.py`
1952. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_window_handoff.py`
1953. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_witness_receipt.py`
1954. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/85_原注具名反应冻结.py`
1955. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_full_body_departure.py`
1956. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/实际门禁.py`
1957. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/早窗取证.py`
1958. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/往返事实.py`
1959. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/左段已闭合.py`
1960. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/配对验收.py`
1961. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/同对象补轮.py`
1962. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档.py`
1963. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/取证.py`
1964. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/空头独立复核/试验.py`
1965. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/穿越后恢复/开发验证.py`
1966. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档已越旧位/开发对照.py`
1967. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/候选窗检查.py`
1968. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/低位试探与原平台/开发取证.py`
1969. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较早已确认的实际穿价/开发取证.py`
1970. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/当前段实际门禁.py`
1971. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/跳空与同价计数.py`
1972. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/研究库候选入口.py`
1973. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/研究库候选入口.py`
1974. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/研究库候选入口.py`
1975. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/开市与重建退离.py`
1976. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/研究库候选入口.py`
1977. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/外沿重复内侧往返.py`
1978. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/开发试价归属.py`
1979. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/研究库候选入口.py`
1980. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/较弱试价实体复核.py`
1981. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/价位与启动整链.py`
1982. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/开发事实.py`
1983. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/研究库候选入口.py`
1984. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/同价跨窗实际门禁.py`
1985. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/接回整链.py`
1986. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/开发取证-归属后.py`
1987. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档-早窗证据.py`
1988. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/空头门禁.py`
1989. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/试价极值核对.py`
1990. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/真实门禁上限/运行.py`
1991. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/接回整链.py`
1992. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/实际门禁.py`
1993. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/收线未回缺口.py`
1994. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/高位未收实际整链.py`
1995. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/研究库候选入口.py`
1996. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较近平台三轮退离/内部重选实际门禁.py`
1997. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/研究库候选入口.py`
1998. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/LK同父窗末次回撤/lk.py`
1999. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK完整曲线_同来源正反形态比较/完整轮廓对照.py`
2000. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/提名.py`
2001. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/C否决复核/提名.py`
2002. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末段推进尚未横住/规则.py`
2003. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py`
2004. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/规则.py`
2005. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/行情证据.py`
2006. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py`
2007. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py`
2008. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/开盘真实回访后再离开/行情证据.py`
2009. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回层前回撤未破整理宽度/规则.py`
2010. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/同层回撤后压缩/规则.py`
2011. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两肩实体分位同向抬升/规则.py`
2012. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两侧同层持续/规则.py`
2013. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py`
2014. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py`
2015. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/新肩横住未收复旧层/规则.py`
2016. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/判据.py`
2017. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/判据.py`
2018. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/判据.py`
2019. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/双肩区间独立检验/肩部候选.py`
2020. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/整段真实成交与留源/整段观察.py`
2021. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/PT实访约束的整段/触带后收回.py`
2022. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/双肩读数.py`
2023. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/展示取证.py`
2024. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py`
2025. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py`
2026. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/仅改SF观察截点.py`
2027. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/跳空延续前的实体启动.py`
2028. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/保留突破段的首根实体穿越.py`
2029. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/同一价格区回踩后的再次启动.py`
2030. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/已放行结构的后续再启动门禁.py`
2031. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破回落确认单因素.py`
2032. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破实体被连续收回.py`
2033. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/旧结构耗尽后的首次完整收盘.py`
2034. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/耗尽前完整交易日在新价层.py`
2035. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/旧整理两端与连续释放.py`
2036. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/持续运行是否已有反向摆动.py`
2037. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/模块化研究/新来源盲测_DL98/已完成摆动归属.py`
2038. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/空头父窗排序单因素.py`
2039. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/four.py`
2040. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/selection.py`
2041. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/relaunch.py`
2042. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/break_gap.py`
2043. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_gap.py`
2044. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/drift.py`
2045. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/wide_return.py`
2046. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/adverse_gap.py`
2047. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/short_pullback.py`
2048. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/failed_push.py`
2049. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_return.py`
2050. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/early_gap.py`
2051. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/two_sided.py`
2052. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/consensus.py`
2053. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_candidates.py`
2054. `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/动能判级.py`
2055. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dn.py`
2056. `/Users/stone/Code/github/stone0090/zq-trade/core/decision.py`
2057. `/Users/stone/Code/github/stone0090/zq-trade/core/platform_evidence.py`
2058. `/Users/stone/Code/github/stone0090/zq-trade/core/release_evidence.py`
2059. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/价带证据.py`
2060. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_signed_runtime.py`
2061. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_signed_input.py`
2062. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_input_producer.py`
2063. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/接回正式门禁.py`
2064. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/外沿诊断.py`
2065. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/120_独立反应全部可用价区的严格上限.py`
2066. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/111_首选价带偏差与反应归属分开.py`
2067. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/104_既有价带的同源留出排序.py`
2068. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/102_新反应证据在原候选中的上限.py`
2069. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/24_同池来源隔离小排序.py`
2070. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/独立候选窗核对.py`
2071. `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/sf.py`
2072. `/Users/stone/Code/github/stone0090/zq-trade/core/gt_platform_evidence.py`
2073. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/实际分档.py`
2074. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/实际外沿/穿价选择.py`
2075. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/共同试价区间.py`
2076. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/不同阶段同价证据.py`
2077. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/市场同价补窗.py`
2078. `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/代表价.py`

## basis worker 拦截契约

`web/services/gt_rating_basis_worker.py` 在 builtins.__import__ 看到 market_runtime 后恢复原 import，并要求模块目录等于 gt_rating_173.WORKER.parent。
- market_runtime.OldMarket.natural(self, *args, **kwargs)：返回 raw，按 entry_sha 收集事实并维护嵌套 current_facts；MarketRuntime.rate(self, ds) 返回 (prediction, ballots)，按 owner/entry_sha/grades 匹配事实。MARKET_CANDIDATE=True 时不包裹 rate，以保留原方法 globals。
- v5_joint_replay.case_features(*args, **kwargs)：保留返回值，提取 row[sha] 与 row[ty][span]。
- 原始行情推理.PriceContours.assess(self, ctx, obs)：保留 vote，以 digest(ctx.dataset) 关联 obs[span] 为 LK 证据。
以上契约由当前源码核对；本测绘执行原 stage，不冒充运行了 basis worker。

## 文件清单

### external_python

| 绝对路径 | bytes | 行数 | 访问证据 |
|---|---:|---:|---|
| `/Users/stone/.local/share/zq-trade/gt173/packages/cloudpickle/__init__.py` | 308 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/cloudpickle/cloudpickle.py` | 58874 | 1552 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/__init__.py` | 5337 | 163 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_cloudpickle_wrapper.py` | 416 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_memmapping_reducer.py` | 28553 | 715 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_multiprocessing_helpers.py` | 1878 | 51 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_parallel_backends.py` | 28766 | 753 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_store_backends.py` | 18211 | 506 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/_utils.py` | 3267 | 120 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/backports.py` | 5450 | 195 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/compressor.py` | 19281 | 572 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/disk.py` | 4332 | 131 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/executor.py` | 5229 | 131 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/__init__.py` | 0 | — | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/__init__.py` | 1105 | 45 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/_base.py` | 1057 | 28 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/__init__.py` | 312 | 14 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/_posix_reduction.py` | 1776 | 67 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/context.py` | 18246 | 517 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/process.py` | 2018 | 85 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/queues.py` | 7322 | 236 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/reduction.py` | 6887 | 223 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/resource_tracker.py` | 20808 | 521 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/spawn.py` | 8626 | 244 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/stdlib_py314_resource_tracker.py` | 19749 | 511 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/backend/utils.py` | 5825 | 183 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/cloudpickle_wrapper.py` | 3592 | 102 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/initializers.py` | 2567 | 80 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/process_executor.py` | 53046 | 1356 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/externals/loky/reusable_executor.py` | 11720 | 310 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/func_inspect.py` | 16363 | 431 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/hashing.py` | 10705 | 270 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/logger.py` | 6594 | 207 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/memory.py` | 46066 | 1255 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle.py` | 29212 | 762 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle_compat.py` | 8451 | 250 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/numpy_pickle_utils.py` | 9497 | 291 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/parallel.py` | 87898 | 2101 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/joblib/pool.py` | 14134 | 362 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/__init__.py` | 3444 | 203 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/__init__.py` | 2319 | 99 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/any_namespace.py` | 4609 | 120 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/column.py` | 5308 | 152 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/dataframe.py` | 17642 | 472 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/expr.py` | 44072 | 1236 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/group_by.py` | 7091 | 182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/namespace.py` | 12388 | 325 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/selectors.py` | 12881 | 337 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/series.py` | 13842 | 410 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/typing.py` | 7487 | 211 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_compliant/window.py` | 505 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_constants.py` | 1674 | 40 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_enum.py` | 1142 | 41 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_exceptions.py` | 1894 | 57 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_expression_parsing.py` | 34047 | 933 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_native.py` | 16032 | 445 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_translate.py` | 10083 | 299 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_typing.py` | 7734 | 182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_typing_compat.py` | 2525 | 86 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/_utils.py` | 84016 | 2442 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dataframe.py` | 140529 | 3449 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dependencies.py` | 26429 | 832 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/dtypes.py` | 33855 | 1061 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/exceptions.py` | 4035 | 122 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr.py` | 114885 | 2612 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_cat.py` | 2190 | 59 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_dt.py` | 32076 | 743 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_list.py` | 14914 | 321 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_name.py` | 4846 | 133 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_str.py` | 31997 | 729 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/expr_struct.py` | 1790 | 47 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/functions.py` | 72697 | 1855 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/plugins.py` | 11758 | 304 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/schema.py` | 14023 | 402 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/selectors.py` | 11518 | 367 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series.py` | 106175 | 3011 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_cat.py` | 2109 | 52 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_dt.py` | 23051 | 647 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_list.py` | 8604 | 267 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_str.py` | 25295 | 661 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/series_struct.py` | 930 | 30 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/__init__.py` | 95 | 5 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/__init__.py` | 39744 | 1235 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/_dtypes.py` | 2750 | 138 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/dependencies.py` | 4066 | 134 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/dtypes.py` | 1110 | 79 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/selectors.py` | 2563 | 99 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v1/typing.py` | 5373 | 152 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/__init__.py` | 43865 | 1312 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/dependencies.py` | 3265 | 128 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/dtypes.py` | 80 | 3 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/selectors.py` | 2563 | 99 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/stable/v2/typing.py` | 2483 | 92 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/translate.py` | 24323 | 696 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/narwhals/typing.py` | 15698 | 441 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/__config__.py` | 5438 | 174 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/__init__.py` | 4193 | 144 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_distributor_init.py` | 611 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/_array_api_compat_vendor.py` | 412 | 9 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/__init__.py` | 992 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/_internal.py` | 2072 | 77 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/__init__.py` | 38 | 1 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_aliases.py` | 18988 | 702 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_fft.py` | 4669 | 213 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_helpers.py` | 32568 | 1079 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_linalg.py` | 6882 | 234 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/common/_typing.py` | 4498 | 189 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/__init__.py` | 1064 | 38 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_aliases.py` | 5666 | 191 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_info.py` | 10795 | 367 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/_typing.py` | 605 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/fft.py` | 714 | 30 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_compat/numpy/linalg.py` | 6517 | 208 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/__init__.py` | 934 | 57 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_delegation.py` | 37258 | 1152 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/__init__.py` | 36 | 1 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_at.py` | 15316 | 463 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_funcs.py` | 25716 | 820 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_lazy.py` | 13811 | 357 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/__init__.py` | 49 | 1 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_compat.py` | 1812 | 74 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_helpers.py` | 19783 | 619 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/_lib/_utils/_typing.py` | 228 | 10 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/array_api_extra/testing.py` | 19464 | 516 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/packaging_version/_structures.py` | 1431 | 61 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_external/packaging_version/version.py` | 16676 | 582 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/__init__.py` | 353 | 14 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_array_api.py` | 44728 | 1193 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_array_api_override.py` | 5638 | 156 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_bunch.py` | 8305 | 229 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_ccallback.py` | 7087 | 251 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_docscrape.py` | 23840 | 761 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_elementwise_iterative_method.py` | 15486 | 357 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_sparse.py` | 946 | 42 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_testutils.py` | 12472 | 376 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_uarray/__init__.py` | 4493 | 116 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_uarray/_backend.py` | 20531 | 707 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/_util.py` | 47122 | 1196 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/deprecation.py` | 9854 | 274 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/doccer.py` | 10721 | 366 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/_lib/uarray.py` | 838 | 31 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/__init__.py` | 14804 | 357 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/_codata.py` | 202505 | 2272 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/_constants.py` | 10572 | 369 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/codata.py` | 614 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/constants/constants.py` | 2250 | 53 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/__init__.py` | 3630 | 114 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_backend.py` | 6964 | 211 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_basic.py` | 64356 | 1670 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_basic_backend.py` | 7401 | 197 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/__init__.py` | 205 | 9 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/basic.py` | 8654 | 251 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/helper.py` | 7064 | 257 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_duccfft/realtransforms.py` | 3630 | 109 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_fftlog.py` | 7999 | 227 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_fftlog_backend.py` | 5357 | 201 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_helper.py` | 11512 | 355 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_realtransforms.py` | 28473 | 759 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/fft/_realtransforms_backend.py` | 2367 | 63 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/__init__.py` | 4373 | 122 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_bvp.py` | 41557 | 1164 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_cubature.py` | 25766 | 731 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/__init__.py` | 256 | 8 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/base.py` | 10539 | 305 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/bdf.py` | 17908 | 484 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/common.py` | 15914 | 454 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/dop853_coefficients.py` | 7237 | 193 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/ivp.py` | 32015 | 760 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/lsoda.py` | 10234 | 229 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/radau.py` | 20143 | 578 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ivp/rk.py` | 28525 | 764 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_lebedev.py` | 262106 | 5453 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_ode.py` | 50828 | 1411 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_odepack_py.py` | 11236 | 271 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quad_vec.py` | 21614 | 666 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quadpack_py.py` | 54620 | 1305 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_quadrature.py` | 49527 | 1350 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/__init__.py` | 328 | 12 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_base.py` | 17927 | 518 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_gauss_kronrod.py` | 8473 | 202 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_gauss_legendre.py` | 1733 | 62 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_rules/_genz_malik.py` | 7299 | 210 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/_tanhsinh.py` | 61957 | 1391 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/dop.py` | 422 | 15 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/lsoda.py` | 438 | 15 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/odepack.py` | 545 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/quadpack.py` | 604 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/integrate/vode.py` | 424 | 15 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/__init__.py` | 4073 | 228 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_bary_rational.py` | 29582 | 752 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_bsplines.py` | 98442 | 2835 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_cubic.py` | 40942 | 1034 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack2.py` | 101393 | 2798 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_impl.py` | 29026 | 828 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_py.py` | 32532 | 906 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_fitpack_repro.py` | 52163 | 1339 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_interpolate.py` | 98090 | 2787 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_ndbspline.py` | 17844 | 518 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_ndgriddata.py` | 12830 | 345 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_pade.py` | 2311 | 80 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_polyint.py` | 39910 | 1051 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbf.py` | 11767 | 292 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp.py` | 19438 | 540 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_common.py` | 973 | 32 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_np.py` | 3056 | 95 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rbfinterp_xp.py` | 7654 | 266 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/_rgi.py` | 33923 | 853 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/fitpack.py` | 702 | 31 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/fitpack2.py` | 817 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/interpnd.py` | 609 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/interpolate.py` | 754 | 30 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/ndgriddata.py` | 636 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/polyint.py` | 672 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/interpolate/rbf.py` | 519 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/__init__.py` | 7426 | 234 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_basic.py` | 76094 | 2097 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp.py` | 65295 | 1707 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_cholesky.py` | 16753 | 465 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_cossin.py` | 9605 | 234 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_ldl.py` | 12670 | 357 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_lu.py` | 12505 | 366 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_polar.py` | 3654 | 113 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_qr.py` | 16542 | 521 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_qz.py` | 16656 | 456 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_schur.py` | 12230 | 337 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_decomp_svd.py` | 19237 | 590 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_expm_frechet.py` | 12416 | 416 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_matfuncs.py` | 26540 | 909 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_misc.py` | 9426 | 275 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_procrustes.py` | 3859 | 119 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_sketches.py` | 7198 | 200 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_solvers.py` | 30122 | 880 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/_special_matrices.py` | 41290 | 1313 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/basic.py` | 753 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/blas.py` | 12934 | 531 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp.py` | 708 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_cholesky.py` | 649 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_lu.py` | 593 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_qr.py` | 567 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_schur.py` | 602 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/decomp_svd.py` | 631 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/interpolative.py` | 31169 | 941 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/lapack.py` | 19658 | 1182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/matfuncs.py` | 744 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/misc.py` | 592 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/linalg/special_matrices.py` | 749 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/__init__.py` | 5207 | 174 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_delegators.py` | 9410 | 303 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_filters.py` | 93373 | 2446 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_fourier.py` | 11266 | 306 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_interpolation.py` | 37697 | 1033 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_measurements.py` | 56274 | 1689 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_morphology.py` | 100962 | 2633 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ndimage_api.py` | 586 | 16 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ni_docstrings.py` | 9046 | 220 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_ni_support.py` | 5216 | 139 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/_support_alternative_backends.py` | 4241 | 122 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/filters.py` | 976 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/fourier.py` | 599 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/interpolation.py` | 664 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/measurements.py` | 788 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/ndimage/morphology.py` | 965 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/__init__.py` | 13279 | 460 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_basinhopping.py` | 29977 | 742 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_bracket.py` | 31340 | 711 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_chandrupatla.py` | 24747 | 551 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_cobyla_py.py` | 11008 | 296 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_cobyqa_py.py` | 2931 | 68 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_constraints.py` | 25257 | 645 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_dcsrch.py` | 25234 | 728 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_differentiable_functions.py` | 29965 | 844 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_differentialevolution.py` | 90019 | 2037 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_direct_py.py` | 11848 | 280 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_dual_annealing.py` | 31232 | 735 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_elementwise.py` | 34741 | 826 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_hessian_update_strategy.py` | 18423 | 479 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_highspy/__init__.py` | 0 | — | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_highspy/_highs_wrapper.py` | 11294 | 338 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_isotonic.py` | 6077 | 157 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lbfgsb_py.py` | 21077 | 585 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linesearch.py` | 27861 | 910 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog.py` | 30240 | 733 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_doc.py` | 61929 | 1434 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_highs.py` | 17145 | 422 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_ip.py` | 46651 | 1141 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_rs.py` | 23146 | 572 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_simplex.py` | 24748 | 663 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_linprog_util.py` | 62738 | 1521 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/__init__.py` | 172 | 5 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/bvls.py` | 5195 | 183 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/common.py` | 20481 | 731 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/dogbox.py` | 12177 | 345 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/least_squares.py` | 42812 | 1044 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/lsq_linear.py` | 15273 | 363 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/trf.py` | 20516 | 587 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_lsq/trf_linear.py` | 7642 | 249 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_milp.py` | 15252 | 395 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_minimize.py` | 53050 | 1199 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_minpack_py.py` | 45578 | 1186 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_nnls.py` | 2607 | 92 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_nonlin.py` | 52424 | 1657 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_numdiff.py` | 37231 | 996 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_optimize.py` | 149865 | 4169 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_qap.py` | 27361 | 717 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_remove_redundancy.py` | 18757 | 522 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_root.py` | 28706 | 733 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_root_scalar.py` | 20383 | 537 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo.py` | 63491 | 1623 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/__init__.py` | 0 | — | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/_complex.py` | 50260 | 1225 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_shgo_lib/_vertex.py` | 13996 | 460 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_slsqp_py.py` | 24433 | 617 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_spectral.py` | 8128 | 260 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_tnc.py` | 17344 | 438 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trlib/__init__.py` | 524 | 12 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion.py` | 11869 | 329 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/__init__.py` | 180 | 6 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/canonical_constraint.py` | 12542 | 390 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/equality_constrained_sqp.py` | 9160 | 231 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/minimize_trustregion_constr.py` | 26579 | 586 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/projections.py` | 13514 | 411 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/qp_subproblem.py` | 22591 | 637 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/report.py` | 1782 | 49 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_constr/tr_interior_point.py` | 14740 | 369 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_dogleg.py` | 4389 | 122 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_exact.py` | 16702 | 459 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_krylov.py` | 3030 | 65 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_trustregion_ncg.py` | 4580 | 126 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/_zeros_py.py` | 57031 | 1487 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/cobyla.py` | 557 | 19 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/elementwise.py` | 1190 | 38 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/lbfgsb.py` | 601 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/linesearch.py` | 535 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/minpack.py` | 664 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/minpack2.py` | 514 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/moduleTNC.py` | 507 | 19 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/nonlin.py` | 710 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/optimize.py` | 877 | 40 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/slsqp.py` | 569 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/tnc.py` | 560 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/optimize/zeros.py` | 620 | 26 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/__init__.py` | 13700 | 322 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_arraytools.py` | 8294 | 264 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_czt.py` | 19572 | 580 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_delegators.py` | 14651 | 573 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_filter_design.py` | 204945 | 6097 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_fir_filter_design.py` | 64168 | 1553 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_lti_conversion.py` | 19651 | 583 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_ltisys.py` | 132377 | 3851 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_max_len_seq.py` | 5060 | 139 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_peak_finding.py` | 48762 | 1307 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_polyutils.py` | 8310 | 257 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_savitzky_golay.py` | 14682 | 391 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_short_time_fft.py` | 103170 | 2291 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_signal_api.py` | 1295 | 31 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_signaltools.py` | 198357 | 5369 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_spectral_py.py` | 97147 | 2489 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_spline_filters.py` | 25458 | 847 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_support_alternative_backends.py` | 18313 | 391 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_upfirdn.py` | 7976 | 219 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_waveforms.py` | 22954 | 685 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_wavelets.py` | 886 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/_whittaker.py` | 18096 | 451 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/bsplines.py` | 651 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/filter_design.py` | 1112 | 28 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/fir_filter_design.py` | 657 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/lti_conversion.py` | 639 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/ltisys.py` | 869 | 25 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/signaltools.py` | 1038 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/spectral.py` | 662 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/spline.py` | 536 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/waveforms.py` | 599 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/wavelets.py` | 510 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/__init__.py` | 2126 | 52 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/_windows.py` | 95045 | 2608 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/signal/windows/windows.py` | 839 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/__init__.py` | 8170 | 296 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_base.py` | 63724 | 1792 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_bsr.py` | 32408 | 904 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_compressed.py` | 52650 | 1351 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_construct.py` | 65343 | 1839 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_coo.py` | 77494 | 1948 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_csc.py` | 12971 | 403 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_csr.py` | 20410 | 604 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_data.py` | 21340 | 583 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_dia.py` | 27242 | 731 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_dok.py` | 27826 | 828 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_extract.py` | 8215 | 246 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_index.py` | 18222 | 491 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_lil.py` | 22782 | 676 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_matrix.py` | 5564 | 179 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_matrix_io.py` | 6230 | 172 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/_sputils.py` | 20464 | 614 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/base.py` | 609 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/bsr.py` | 561 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/compressed.py` | 550 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/construct.py` | 812 | 38 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/coo.py` | 592 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csc.py` | 561 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/__init__.py` | 7842 | 210 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/_laplacian.py` | 18277 | 563 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csgraph/_validation.py` | 2854 | 71 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/csr.py` | 561 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/data.py` | 504 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/dia.py` | 561 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/dok.py` | 561 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/extract.py` | 567 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/lil.py` | 562 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/__init__.py` | 4228 | 150 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/__init__.py` | 2039 | 71 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/_add_newdocs.py` | 3743 | 147 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_dsolve/linsolve.py` | 33636 | 933 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/__init__.py` | 460 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/_svds.py` | 19790 | 535 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/arpack/__init__.py` | 562 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/arpack/arpack.py` | 70242 | 1789 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/lobpcg/__init__.py` | 420 | 16 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_eigen/lobpcg/lobpcg.py` | 41982 | 1109 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_expm_multiply.py` | 26484 | 816 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_funm_multiply_krylov.py` | 12182 | 340 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_interface.py` | 41375 | 1236 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/__init__.py` | 479 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/_gcrotmk.py` | 15868 | 506 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/iterative.py` | 33619 | 1058 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lgmres.py` | 8704 | 232 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lsmr.py` | 15841 | 494 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/lsqr.py` | 21425 | 591 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/minres.py` | 11183 | 379 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/tfqmr.py` | 6231 | 182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_isolve/utils.py` | 3490 | 123 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_matfuncs.py` | 29333 | 939 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_norm.py` | 6307 | 201 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_onenormest.py` | 11945 | 364 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_special_sparse_arrays.py` | 34350 | 952 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/_svdp.py` | 10920 | 304 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/dsolve.py` | 654 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/eigen.py` | 626 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/interface.py` | 573 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/isolve.py` | 649 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/linalg/matfuncs.py` | 570 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/sparsetools.py` | 516 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/sparse/sputils.py` | 508 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/__init__.py` | 3780 | 130 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_geometric_slerp.py` | 8619 | 256 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_kdtree.py` | 37882 | 1021 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_plotutils.py` | 7191 | 263 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_procrustes.py` | 4427 | 132 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/_spherical_voronoi.py` | 13512 | 339 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/ckdtree.py` | 523 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/distance.py` | 92035 | 2942 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/kdtree.py` | 636 | 25 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/qhull.py` | 622 | 25 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/__init__.py` | 826 | 31 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rigid_transform.py` | 72976 | 1975 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rigid_transform_xp.py` | 16849 | 448 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation.py` | 107155 | 2856 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_groups.py` | 4422 | 140 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_spline.py` | 14244 | 465 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/_rotation_xp.py` | 44387 | 1140 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/spatial/transform/rotation.py` | 556 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/__init__.py` | 31851 | 842 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_basic.py` | 108195 | 3504 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_ellip_harm.py` | 5396 | 214 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_input_validation.py` | 474 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_lambertw.py` | 3962 | 149 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_logsumexp.py` | 14437 | 420 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_multiufuncs.py` | 22705 | 744 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_orthogonal.py` | 82368 | 2856 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_sf_error.py` | 375 | 15 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_spfun_stats.py` | 5624 | 178 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_spherical_bessel.py` | 12786 | 401 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_support_alternative_backends.py` | 31149 | 933 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/_ufunc_tools.py` | 6346 | 162 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/add_newdocs.py` | 436 | 15 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/basic.py` | 1546 | 84 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/orthogonal.py` | 1724 | 45 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/sf_error.py` | 573 | 20 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/specfun.py` | 552 | 21 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/special/spfun_stats.py` | 535 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/__init__.py` | 18567 | 644 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_axis_nan_policy.py` | 33327 | 725 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_binned_statistic.py` | 32940 | 806 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_binomtest.py` | 15336 | 417 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_bws_test.py` | 8502 | 204 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_censored_data.py` | 18539 | 468 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_common.py` | 172 | 5 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_constants.py` | 1002 | 42 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_continuous_distns.py` | 412887 | 12628 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_correlation.py` | 30619 | 731 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_covariance.py` | 23645 | 672 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_crosstab.py` | 7035 | 198 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_discrete_distns.py` | 66795 | 2105 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distn_infrastructure.py` | 155187 | 4274 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distr_params.py` | 9083 | 300 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_distribution_infrastructure.py` | 234051 | 5764 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_entropy.py` | 15792 | 431 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_finite_differences.py` | 4168 | 145 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_fit.py` | 59675 | 1349 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_hypotests.py` | 88494 | 2201 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_kde.py` | 26346 | 765 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_ksstats.py` | 20128 | 600 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_levy_stable/__init__.py` | 46463 | 1247 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mannwhitneyu.py` | 21838 | 537 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mgc.py` | 21396 | 552 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_morestats.py` | 194421 | 5086 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mstats_basic.py` | 130187 | 3833 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_mstats_extras.py` | 16409 | 520 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_multicomp.py` | 17093 | 457 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_multivariate.py` | 274024 | 8054 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_new_distributions.py` | 19418 | 551 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_odds_ratio.py` | 17005 | 466 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_page_trend_test.py` | 19311 | 488 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_probability_distribution.py` | 74830 | 2091 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_qmc.py` | 107618 | 2951 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_qmvnt.py` | 16467 | 475 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_quantile.py` | 33448 | 816 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_rcont/__init__.py` | 84 | 4 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_relative_risk.py` | 9571 | 263 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_resampling.py` | 106522 | 2425 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_sensitivity_analysis.py` | 25124 | 718 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_stats_mstats_common.py` | 1185 | 34 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_stats_py.py` | 441238 | 11250 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_survival.py` | 26051 | 686 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_tukeylambda_stats.py` | 6881 | 199 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_variation.py` | 4908 | 133 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_warnings_errors.py` | 1534 | 62 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/_wilcoxon.py` | 11149 | 284 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/biasedurn.py` | 431 | 16 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/contingency.py` | 18864 | 526 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/distributions.py` | 859 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/kde.py` | 516 | 18 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/morestats.py` | 957 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats.py` | 2466 | 140 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats_basic.py` | 1394 | 42 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mstats_extras.py` | 721 | 25 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/mvn.py` | 498 | 17 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/qmc.py` | 11703 | 236 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/stats/stats.py` | 1475 | 43 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/scipy/version.py` | 318 | 12 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/__check_build/__init__.py` | 1880 | 54 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/__init__.py` | 4520 | 151 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_config.py` | 16099 | 435 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_distributor_init.py` | 424 | 13 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/__init__.py` | 830 | 37 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/link.py` | 7487 | 268 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/_loss/loss.py` | 59075 | 1714 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/base.py` | 49206 | 1407 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/__init__.py` | 761 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_base.py` | 4328 | 139 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_callback_context.py` | 21930 | 568 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_callback_support.py` | 5707 | 170 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_progressbar.py` | 11376 | 298 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_scoring_monitor.py` | 12035 | 306 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/callback/_transport.py` | 7699 | 185 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/__init__.py` | 661 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/_column_transformer.py` | 60495 | 1521 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/compose/_target.py` | 15249 | 414 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/__init__.py` | 1278 | 50 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_elliptic_envelope.py` | 9097 | 266 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_empirical_covariance.py` | 12312 | 368 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_graph_lasso.py` | 40794 | 1150 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_robust_covariance.py` | 36429 | 925 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/covariance/_shrunk_covariance.py` | 28079 | 822 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/__init__.py` | 1524 | 50 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_base.py` | 7465 | 219 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_dict_learning.py` | 78693 | 2341 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_factor_analysis.py` | 15281 | 457 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_fastica.py` | 26568 | 812 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_incremental_pca.py` | 16333 | 423 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_kernel_pca.py` | 22651 | 579 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_lda.py` | 34215 | 956 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_nmf.py` | 81635 | 2404 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_pca.py` | 34219 | 852 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_sparse_pca.py` | 17986 | 551 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/decomposition/_truncated_svd.py` | 11748 | 322 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/discriminant_analysis.py` | 43934 | 1196 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/dummy.py` | 24390 | 700 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/__init__.py` | 1518 | 45 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_bagging.py` | 52904 | 1480 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_base.py` | 10604 | 313 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_bootstrap.py` | 2589 | 69 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_forest.py` | 119473 | 3081 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_gb.py` | 87833 | 2213 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/__init__.py` | 246 | 8 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/binning.py` | 16216 | 386 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/gradient_boosting.py` | 92859 | 2260 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/grower.py` | 32849 | 820 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_hist_gradient_boosting/predictor.py` | 5122 | 149 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_iforest.py` | 24517 | 680 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_stacking.py` | 43504 | 1145 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_voting.py` | 25236 | 738 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/ensemble/_weight_boosting.py` | 39740 | 1130 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/exceptions.py` | 7703 | 249 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/__init__.py` | 42 | 5 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_array_api_compat_vendor.py` | 198 | 5 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_numpydoc/docscrape.py` | 23691 | 759 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/__init__.py` | 0 | — | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/_structures.py` | 2922 | 90 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/_packaging/version.py` | 16133 | 535 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/__init__.py` | 986 | 22 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/_internal.py` | 2072 | 77 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/__init__.py` | 38 | 1 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_aliases.py` | 18988 | 702 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_fft.py` | 4669 | 213 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_helpers.py` | 33336 | 1097 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_linalg.py` | 6882 | 234 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/common/_typing.py` | 4498 | 189 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/__init__.py` | 1050 | 37 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_aliases.py` | 5666 | 191 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_info.py` | 10795 | 367 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/_typing.py` | 605 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/fft.py` | 714 | 30 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_compat/numpy/linalg.py` | 6517 | 208 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/__init__.py` | 1356 | 56 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/__init__.py` | 411 | 27 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_creation.py` | 1491 | 43 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_elementwise.py` | 11284 | 351 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_indexing.py` | 1993 | 68 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_inspection.py` | 1479 | 45 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_linalg.py` | 1450 | 47 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_manipulation.py` | 3064 | 99 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_searching.py` | 1348 | 44 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_set.py` | 2794 | 87 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_sorting.py` | 681 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_agnostic/_statistical.py` | 5549 | 180 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_at.py` | 15555 | 468 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_creation.py` | 4581 | 146 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_elementwise.py` | 12833 | 368 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_indexing.py` | 8271 | 258 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lazy.py` | 13392 | 334 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/__init__.py` | 36 | 1 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_compat.py` | 1803 | 74 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_helpers.py` | 20043 | 618 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_lib/_typing.py` | 717 | 39 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_linalg.py` | 3045 | 102 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_manipulation.py` | 8975 | 284 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_searching.py` | 3163 | 88 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_set.py` | 6288 | 212 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_sorting.py` | 6638 | 206 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/_statistical.py` | 14681 | 425 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/testing/__init__.py` | 340 | 19 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/externals/array_api_extra/testing/_testing.py` | 37405 | 1020 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/isotonic.py` | 17387 | 515 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/__init__.py` | 2766 | 108 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_base.py` | 31056 | 928 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_bayes.py` | 29065 | 826 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_coordinate_descent.py` | 120189 | 3430 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/__init__.py` | 343 | 16 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/_newton_solver.py` | 25747 | 637 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_glm/glm.py` | 33220 | 938 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_huber.py` | 12752 | 363 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_least_angle.py` | 83080 | 2352 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_linear_loss.py` | 35681 | 862 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_logistic.py` | 99667 | 2566 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_omp.py` | 39398 | 1153 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_passive_aggressive.py` | 21164 | 622 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_perceptron.py` | 7593 | 226 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_quantile.py` | 10552 | 301 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_ransac.py` | 25710 | 727 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_ridge.py` | 109277 | 3073 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_sag.py` | 12350 | 370 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_stochastic_gradient.py` | 94072 | 2680 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/linear_model/_theil_sen.py` | 15729 | 449 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/__init__.py` | 5018 | 192 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_base.py` | 7603 | 209 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_classification.py` | 154811 | 4087 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_pairwise_distances_reduction/__init__.py` | 5177 | 112 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_pairwise_distances_reduction/_dispatcher.py` | 30032 | 763 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/__init__.py` | 79 | 2 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/confusion_matrix.py` | 17363 | 499 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/det_curve.py` | 13260 | 388 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/precision_recall_curve.py` | 34959 | 925 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/regression.py` | 14706 | 413 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_plot/roc_curve.py` | 26469 | 745 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_ranking.py` | 89136 | 2347 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_regression.py` | 67044 | 1967 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/_scorer.py` | 40742 | 1168 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/__init__.py` | 1509 | 56 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_bicluster.py` | 3647 | 114 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_supervised.py` | 45062 | 1326 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/cluster/_unsupervised.py` | 17987 | 487 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/metrics/pairwise.py` | 92367 | 2693 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/__init__.py` | 2864 | 106 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_classification_threshold.py` | 33025 | 894 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_plot.py` | 34606 | 885 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_search.py` | 85371 | 2126 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_split.py` | 112741 | 3080 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/model_selection/_validation.py` | 96083 | 2547 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/__init__.py` | 1468 | 49 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_base.py` | 52591 | 1403 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_classification.py` | 35154 | 923 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_graph.py` | 24684 | 709 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_kde.py` | 12359 | 363 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_lof.py` | 20231 | 523 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_nca.py` | 19943 | 534 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_nearest_centroid.py` | 13095 | 356 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_regression.py` | 18369 | 518 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/neighbors/_unsupervised.py` | 6283 | 179 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/pipeline.py` | 88267 | 2274 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/__init__.py` | 1671 | 68 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_data.py` | 130712 | 3766 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_discretization.py` | 20409 | 536 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_encoders.py` | 68525 | 1700 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_function_transformer.py` | 16893 | 441 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_label.py` | 35342 | 1072 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_polynomial.py` | 51003 | 1257 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/preprocessing/_target_encoder.py` | 26776 | 678 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/__init__.py` | 509 | 29 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_base.py` | 44790 | 1307 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_bounds.py` | 3483 | 98 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/svm/_classes.py` | 68141 | 1829 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/__init__.py` | 596 | 24 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_classes.py` | 77225 | 1983 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_export.py` | 40952 | 1182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/tree/_reingold_tilford.py` | 5157 | 188 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/__init__.py` | 2395 | 83 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_arpack.py` | 1223 | 33 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_array_api.py` | 51071 | 1410 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_available_if.py` | 2945 | 96 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_bunch.py` | 2175 | 70 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_chunking.py` | 5457 | 178 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_dataframe.py` | 2850 | 123 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_encode.py` | 11773 | 370 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_indexing.py` | 24040 | 683 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_mask.py` | 5004 | 182 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_metadata_requests.py` | 71259 | 1910 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_missing.py` | 1565 | 70 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_optional_dependencies.py` | 1735 | 62 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_param_validation.py` | 28604 | 910 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_plotting.py` | 17520 | 467 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/__init__.py` | 79 | 2 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/base.py` | 6412 | 164 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/common.py` | 2654 | 82 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/estimator.py` | 21097 | 574 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/features.py` | 2413 | 76 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/fitted_attributes.py` | 5177 | 166 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/params.py` | 4521 | 129 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_response.py` | 11480 | 307 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_set_output.py` | 15334 | 472 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_show_versions.py` | 2586 | 116 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_sparse.py` | 1233 | 39 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_tags.py` | 10029 | 302 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_unique.py` | 2972 | 108 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_user_interface.py` | 1485 | 57 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/class_weight.py` | 9355 | 250 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/deprecation.py` | 3489 | 123 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/discovery.py` | 8743 | 255 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/extmath.py` | 51716 | 1482 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/fixes.py` | 19512 | 547 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/metadata_routing.py` | 611 | 23 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/metaestimators.py` | 6582 | 177 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/multiclass.py` | 21283 | 599 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/optimize.py` | 13971 | 463 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/parallel.py` | 8102 | 214 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/random.py` | 3798 | 103 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/sparsefuncs.py` | 24891 | 808 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/stats.py` | 9728 | 216 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/validation.py` | 111995 | 3064 | executed |
| `/Users/stone/.local/share/zq-trade/gt173/packages/threadpoolctl.py` | 82267 | 2092 | executed |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗与判级/否决价区分离预检.py` | 5455 | 144 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗与判级/固定点判级拆解.py` | 5342 | 130 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL主窗改判溯源/主窗分歧逐层取证.py` | 8166 | 192 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/双缺口隔断.py` | 3467 | 89 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/同段首破收线.py` | 4434 | 110 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/提前收线的低沿证据.py` | 3427 | 90 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/本轮基线.py` | 1471 | 34 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/研究行情入口.py` | 920 | 25 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/跳空前未重建收线.py` | 4681 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL价区接续/跳过旧沿的回访.py` | 2047 | 61 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL原始窗/转折前不计入后段.py` | 3711 | 92 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL原始门禁取证/实价否决链追踪.py` | 6015 | 133 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/二次释放窗上界.py` | 3047 | 68 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/原边重新收穿.py` | 4634 | 122 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/已验研究基线.py` | 2588 | 70 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/穿远端收线候选.py` | 5398 | 131 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/远端重启局部窗口.py` | 4335 | 114 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/重启短窗候选.py` | 5628 | 129 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双次收线/重过原边候选.py` | 4272 | 98 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/分段估算独立根数.py` | 4571 | 129 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/双边接续放行.py` | 4834 | 125 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/新成交层门禁.py` | 4760 | 129 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/缺口与实体价层.py` | 2691 | 74 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/缺口两侧结构抽样.py` | 5369 | 120 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/足长往返成对.py` | 4067 | 106 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL双边复核/重复低沿与有效上沿.py` | 1061 | 31 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同价正反初判/同价配对的九十根初判.py` | 8649 | 208 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同价正反初判/真实九十根初判候选.py` | 6968 | 180 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同入口窗/同入口窗对照.py` | 5714 | 136 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/候选入口.py` | 1927 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/冻结评测.py` | 6324 | 149 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/层间证据.py` | 2701 | 60 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/整理否决.py` | 2693 | 57 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL同段根数/训练取证.py` | 4785 | 112 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL回区双侧/跨九十根的双边时序.py` | 7678 | 173 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/两次被拒的启动外沿.py` | 4501 | 112 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/九十根前已经发生完整回摆.py` | 2985 | 84 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/完整成交越界解除旧支撑.py` | 1693 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑冻结补证复算.py` | 7752 | 169 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑对侧仍在范围内.py` | 2297 | 57 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL外沿共用/旧支撑是否持续在场.py` | 3712 | 105 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/价区缺失核对.py` | 5638 | 123 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/同段换层候选.py` | 5836 | 127 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL多空证据/成交地板换层.py` | 1252 | 30 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/位移后同一宽窗.py` | 3842 | 101 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/宽窗初段实质回访.py` | 2924 | 74 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL宽窗锚点/左端先止跌.py` | 4594 | 122 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/久离后回访.py` | 4118 | 106 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/久离后回访实际门禁.py` | 5388 | 131 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/候选行情入口.py` | 1846 | 48 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/回访保留独立释放.py` | 3796 | 87 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/往返开发对照.py` | 5554 | 132 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL往返归属/往返证据.py` | 4474 | 111 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/回摆短端候选.py` | 6472 | 170 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/成交中心的留存.py` | 4960 | 136 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/整理端点的回摆动力.py` | 6613 | 150 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/成交分段候选.py` | 8756 | 212 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/成交分段对照.py` | 5718 | 135 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交分段/足长新图抽样.py` | 4050 | 103 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/价格复现的起点排序.py` | 8551 | 200 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/反向事件晚收线.py` | 5460 | 130 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL整理归属/跨九十根对照抽样.py` | 4834 | 121 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/尾段形态初判候选.py` | 7641 | 181 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/形态输入单因素.py` | 3794 | 95 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/推进与真实归还.py` | 5386 | 116 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL早期分类输入/早期DL入力取证.py` | 8640 | 208 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/前段占据再破位.py` | 1743 | 48 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/双破位新段接入.py` | 5472 | 135 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/段落事件账本.py` | 6874 | 166 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL时序归属/连续两次远端破位.py` | 4307 | 108 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/收线的结构归属.py` | 5895 | 152 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/未获成交的试探回收.py` | 3739 | 94 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL有效收线/试探回收入口候选.py` | 6088 | 144 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/单根收盘换层.py` | 4071 | 105 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/同向推进的第九十根.py` | 3799 | 102 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/收盘换层门禁.py` | 6008 | 158 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL来路确认/本轮验收基线.py` | 1106 | 24 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL模块独立评测/DL模块评测.py` | 12921 | 277 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/保留九十根只换左侧行情.py` | 2508 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/原成交与后段归属.py` | 2838 | 74 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/外沿破后重过旧价.py` | 3443 | 93 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/独立破位后的新段接入.py` | 4640 | 121 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/短窗上界接入.py` | 4666 | 124 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL短窗上界/连续成交层的上界.py` | 3982 | 106 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗口取证.py` | 4794 | 106 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗基准冷算.py` | 2858 | 75 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗换区候选.py` | 6135 | 145 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/分歧窗训练对照.py` | 4436 | 114 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL窗口真实分歧/短台两次换区.py` | 3378 | 86 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL缺口内新台/旧空档中的新成交.py` | 4865 | 126 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL缺口内新台/空档新台候选.py` | 7577 | 183 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/整段起点选择.py` | 6168 | 129 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/第九十根直接监督.py` | 4028 | 98 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/起点前后配对.py` | 12991 | 282 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL起点配对/足长共识验收.py` | 6041 | 142 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/不同尺度回归价区.py` | 5123 | 119 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/两次独立成交区的分界.py` | 6438 | 153 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/九十根前已成交新段保护.py` | 2100 | 62 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/价区成交量分布单因素.py` | 5013 | 124 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/全243条真实断层候选原行情验收.py` | 4499 | 99 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/前次释放与当前分段.py` | 4810 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史回旧层与真换层读数.py` | 3525 | 81 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史已收时段抽样.py` | 7352 | 168 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史旧价回返独立抽样.py` | 4055 | 99 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史终判市场方向补足.py` | 2651 | 69 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史自动终判队列.py` | 7157 | 167 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史足长收敛真实自动入口.py` | 2476 | 62 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史首破人工与自动验收.py` | 5560 | 124 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/历史首破选点补证抽样.py` | 4946 | 123 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/原宽区回摆后的逐步收敛.py` | 4192 | 106 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/原自动终判与独立整理冲突补图.py` | 5121 | 121 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/另源备用窗真实断层候选验收.py` | 3048 | 64 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同价带先破与重复确认.py` | 5263 | 124 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同向已释放短窗上界候选.py` | 9025 | 223 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次释放首收完整复算.py` | 3617 | 88 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次首收另源候选验收.py` | 2625 | 54 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同次首收另源行情抽样.py` | 4062 | 88 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段先后足长真实入参.py` | 3704 | 84 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段归属区间监督.py` | 6065 | 142 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/同段起点新来源实际输入.py` | 1724 | 47 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/四窗同起价持续回访候选.py` | 8000 | 207 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/回到早中晚实价时保留旧整理.py` | 4921 | 140 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/回访之间有独立实体换区.py` | 5557 | 144 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/备用窗到行情首根的独立补图.py` | 3698 | 94 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点全训练校准.py` | 4482 | 117 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点整理归属.py` | 7172 | 159 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/多切点真实自动候选.py` | 8800 | 226 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/完整窗口介入.py` | 8857 | 189 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/实际独立换层贯穿两个判级点.py` | 3066 | 70 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/已验DL研究基线.py` | 1558 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/往返特征分来源评分边界.py` | 2819 | 74 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交价位往返路径.py` | 4939 | 121 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交往返与旧窗可信边界候选.py` | 8593 | 211 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/成交日否决的同段稳定性.py` | 6034 | 141 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/截窗左缘前真实独立换层.py` | 5414 | 130 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/收线右侧时间对照.py` | 5882 | 142 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/整理归属新图备选.py` | 4323 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/新旧均衡分段单因素.py` | 4711 | 122 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/新来源实际森林入参.py` | 4197 | 104 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/旧突破候选回归验收.py` | 3434 | 72 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/旧突破首次失守候选.py` | 6734 | 180 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/早收线同价带实际重算.py` | 4210 | 96 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/早收线同价带验收.py` | 4086 | 94 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/晚段换层用独立裸图核验.py` | 3616 | 88 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/本轮已验DL基线.py` | 1700 | 44 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/独立换层两段同证据固定验收.py` | 3658 | 98 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/独立根数回归留出.py` | 7079 | 150 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/窗口对照输入.py` | 1850 | 41 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口先破正式研究验收.py` | 5750 | 136 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口出区后的历史与当前.py` | 5114 | 108 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/缺口重新跨轨之前的完整事件.py` | 2885 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长外沿后的缺口承接.py` | 3167 | 76 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长外沿缺口真实入口.py` | 3740 | 79 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/足长收敛历史原图抽样.py` | 2938 | 75 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/跨期回访间另有完整运行.py` | 7106 | 180 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/重复试边后同次释放首收.py` | 4762 | 107 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/首收待推进的原筛.py` | 4546 | 103 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL完整窗口对照/首根备用窗跨时段独立抽样.py` | 4938 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/prior_worker.py` | 2888 | 72 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py` | 1269 | 33 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py` | 2633 | 69 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py` | 2303 | 49 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261203_600655复核/对照.py` | 2976 | 68 | executed |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/同段边界.py` | 2263 | 49 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py` | 1135 | 33 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续跌离.py` | 3103 | 75 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py` | 1287 | 40 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/试算.py` | 5468 | 129 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py` | 2197 | 64 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/归属.py` | 2068 | 39 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/结构验证.py` | 2515 | 69 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_品种库DL复核/复核.py` | 6315 | 135 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py` | 4982 | 114 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py` | 6477 | 135 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/shared-v22/runtime/gt_rating_qualification.py` | 38683 | 801 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/双破后恢复候选-冷启动/runtime/dl_double_break_recovery.py` | 2767 | 71 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/SF区内回升-复算DN/sf_band_reentry.py` | 17134 | 341 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/disjoint_protection.py` | 2784 | 61 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第三阶段/短价带共用试验/short_platform.py` | 7132 | 141 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-check-older-occupation-after-adverse-move/dl_reoccupation_before_departure.py` | 6552 | 147 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-postrelease-band-watch/current_watch_rule.py` | 29503 | 585 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recheck-terminal-wait-on-retained-platform/watch_same_band_after_rejected_crossing.py` | 4023 | 88 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/dl_reoccupation_before_departure.py` | 7157 | 159 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-recover-occupied-range-with-verified-platform/pt_distinct_trade_before_next_open.py` | 4164 | 94 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/expired_unqualified_excursion.py` | 2392 | 51 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/rejected_historical_edge_probe.py` | 2218 | 48 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-confirmed-extension-and-return/returned_after_unqualified_progress.py` | 1811 | 41 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/acceptance_after_unqualified_displacement.py` | 3042 | 65 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-reobserve-after-session-price-confirmation/session_reprice_after_unqualified_move.py` | 1884 | 36 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/lk_continuity_of_occupied_tail.py` | 1557 | 35 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-stabilize-contour-at-restored-band/sf_reoccupation_of_established_range.py` | 2553 | 52 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/dl_recover_balance.py` | 118185 | 2234 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/scripts/gt_rating_dn.py` | 9520 | 100 | executed,read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/stage/web/services/dl_failed_departure.py` | 7823 | 172 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-recovered-origin-and-fresh-platform/current_watch_rule.py` | 37366 | 756 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_prior_rotations.py` | 2034 | 55 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/dl_replacement.py` | 2820 | 67 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-watch-confirmed-rounds/pt_tail_overlap.py` | 9114 | 183 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/动能判级.py` | 3708 | 86 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/正式行情入口.py` | 1362 | 30 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/正式行情入口.py` | 8921 | 176 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/同段先行释放.py` | 1853 | 43 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF先行释放/行情入口.py` | 5327 | 119 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/持续运行是否已有反向摆动.py` | 3957 | 98 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/旧整理两端与连续释放.py` | 9138 | 183 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF对标LK/空头父窗排序单因素.py` | 6195 | 129 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/保留突破段的首根实体穿越.py` | 960 | 24 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/同一价格区回踩后的再次启动.py` | 4581 | 98 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/已放行结构的后续再启动门禁.py` | 7960 | 161 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/旧结构耗尽后的首次完整收盘.py` | 2606 | 66 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/耗尽前完整交易日在新价层.py` | 4788 | 109 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/跳空延续前的实体启动.py` | 1126 | 25 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破回落确认单因素.py` | 3450 | 81 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/SF独立观察点/首破实体被连续收回.py` | 3846 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/仅改SF观察截点.py` | 4249 | 98 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/从完整父窗补先行段.py` | 7739 | 163 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/完整父窗运行入口.py` | 2668 | 69 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/旧价层与箱内试位.py` | 4921 | 122 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/20261128_SF第二阶段/父窗首次实体穿越.py` | 3768 | 92 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/规则副本/模块化研究/新来源盲测_DL98/已完成摆动归属.py` | 6793 | 125 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/正式行情入口.py` | 9739 | 214 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/adverse_gap.py` | 1038 | 27 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/break_gap.py` | 1114 | 29 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/consensus.py` | 1218 | 34 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_gap.py` | 1172 | 32 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/contained_return.py` | 1019 | 25 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/drift.py` | 1842 | 39 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/early_gap.py` | 1030 | 26 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/failed_push.py` | 1096 | 26 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/four.py` | 870 | 23 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/relaunch.py` | 3048 | 66 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/selection.py` | 3812 | 83 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/short_pullback.py` | 1027 | 25 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/two_sided.py` | 855 | 21 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/规则/wide_return.py` | 1310 | 31 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/06_官方基线.py` | 7411 | 175 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/07_启用研究范围.py` | 12447 | 252 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/08_登记PT参考.py` | 6329 | 145 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/09_首轮选线单因素.py` | 10523 | 232 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/102_新反应证据在原候选中的上限.py` | 3492 | 73 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/104_既有价带的同源留出排序.py` | 11765 | 241 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/10_排序单因素.py` | 5793 | 119 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/111_首选价带偏差与反应归属分开.py` | 4933 | 108 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/120_独立反应全部可用价区的严格上限.py` | 7929 | 186 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/13_首触价单因素.py` | 4327 | 102 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/17_同组反应代表.py` | 3705 | 80 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/18_触价代表先核收盘.py` | 4392 | 93 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/24_同池来源隔离小排序.py` | 7952 | 173 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/27_报价精度单因素.py` | 3156 | 65 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/28_首次进带方向.py` | 3990 | 82 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/29_合并证据候选.py` | 4974 | 112 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/50_PT响应时序验证.py` | 7501 | 148 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/52_两批封存与研究范围复核.py` | 6413 | 143 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/53_已证进带归属单因素.py` | 5104 | 103 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/55_旧库固定分母与DL逐例锁.py` | 7370 | 174 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/65_正式位置的候选窗与PT预算.py` | 7119 | 153 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/70_嵌套窗交叉证据.py` | 5058 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/72_独立窗交接模块验收.py` | 5730 | 115 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/80_PT价带与具名反应同时验收.py` | 3995 | 81 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/85_原注具名反应冻结.py` | 4845 | 116 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/87_扩围验收独立试价.py` | 4974 | 103 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/88_PT候选价与试价可达诊断.py` | 5716 | 119 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/96_参考窗下三轮与全登记的包络.py` | 3931 | 82 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/C否决复核/提名.py` | 1157 | 25 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两侧同层持续/规则.py` | 2135 | 54 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/两肩实体分位同向抬升/规则.py` | 890 | 23 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/分段与末段都未横住/规则.py` | 1292 | 28 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/PT实访约束的整段/触带后收回.py` | 4675 | 113 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/双肩区间独立检验/肩部候选.py` | 3189 | 82 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/双肩读数.py` | 1966 | 40 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/行情入口.py` | 6879 | 152 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/判据.py` | 5470 | 105 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末根开盘区失守/行情入口.py` | 3331 | 83 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/判据.py` | 10596 | 230 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-末段前史确认/行情入口.py` | 3505 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/判据.py` | 4647 | 104 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-缺口重排迟滞/行情入口.py` | 3425 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/整段真实成交与留源/整段观察.py` | 5091 | 121 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回层锁定/行情入口.py` | 3513 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-回撤宽度与压缩/行情入口.py` | 3344 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-实体分位/行情入口.py` | 3259 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-成交层回访/行情入口.py` | 3167 | 81 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-新肩收复核验/行情入口.py` | 3489 | 90 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/合并-末段双窗推进/行情入口.py` | 3483 | 90 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/同层回撤后压缩/规则.py` | 2520 | 53 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回到原价层并保持/行情证据.py` | 2668 | 60 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/行情证据.py` | 1803 | 38 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回升后失守收盘底/规则.py` | 321 | 10 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/回层前回撤未破整理宽度/规则.py` | 1415 | 31 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/开盘真实回访后再离开/行情证据.py` | 1845 | 40 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-落底与推进/行情入口.py` | 3894 | 94 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/整合-轮廓证据/行情入口.py` | 3138 | 82 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/新肩横住未收复旧层/规则.py` | 1897 | 44 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/提名.py` | 581 | 14 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/方向模板支持/独立运行.py` | 4290 | 98 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末段推进尚未横住/规则.py` | 1542 | 35 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/末端逐层推进未回肩/规则.py` | 2195 | 50 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/价带证据.py` | 2573 | 52 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT分档230/取证.py` | 5629 | 131 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_check.py` | 3410 | 77 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_component.py` | 1251 | 34 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_full_body_departure.py` | 3041 | 76 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_horizontal_line.py` | 6976 | 137 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_module.py` | 3329 | 70 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_quote_units.py` | 2534 | 54 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_reaction_stream.py` | 3786 | 91 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_window_handoff.py` | 3838 | 91 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT技术验证/pt_witness_receipt.py` | 3112 | 62 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/开发核验.py` | 5170 | 117 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档两轮新位/接回整链.py` | 5423 | 127 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档启动从旧位外侧/开发检验.py` | 4821 | 109 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档已越旧位/开发对照.py` | 4808 | 110 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档待确认试价/开发核对.py` | 4562 | 107 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/外沿诊断.py` | 4824 | 96 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/接回正式门禁.py` | 6779 | 150 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档有效外沿/独立候选窗核对.py` | 2806 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/C档末根新外沿/三轮检验.py` | 4115 | 92 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/开市与重建退离.py` | 4925 | 109 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档分时与重建/研究库候选入口.py` | 2423 | 56 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/S档强反应/退回整理核心/开发核验.py` | 4850 | 106 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/价位与启动整链.py` | 8632 | 166 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/开发事实.py` | 4771 | 98 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/研究库候选入口.py` | 2424 | 56 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/试价极值核对.py` | 2876 | 60 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮共价与实体/较弱试价实体复核.py` | 6234 | 134 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/三轮水平线可达/开发扫描.py` | 4375 | 111 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/外沿重复内侧往返.py` | 4573 | 100 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/开发试价归属.py` | 5576 | 117 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/两轮价带与启动/研究库候选入口.py` | 2424 | 56 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/同对象补轮.py` | 6595 | 151 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档-早窗证据.py` | 10866 | 207 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/实际评档.py` | 14153 | 282 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/开发验收.py` | 4797 | 110 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/价带双边界/摆动独立提名.py` | 6066 | 130 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/低位试探与原平台/开发取证.py` | 3255 | 83 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/分档对象消融/同组三轮核对.py` | 3979 | 88 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/不同阶段同价证据.py` | 4936 | 100 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/共同试价区间.py` | 4771 | 101 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/历史平台与未试价/研究库候选入口.py` | 4592 | 89 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/只移触价内沿/开发取证.py` | 3487 | 90 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同带完整试价/开发取证.py` | 3762 | 83 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/左段已闭合.py` | 3241 | 80 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/往返事实.py` | 3532 | 78 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/配对验收.py` | 4057 | 94 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带扩展/有效域.py` | 4383 | 103 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同轮价带裁决/相同试价提名.py` | 2852 | 77 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/研究库候选入口.py` | 4595 | 89 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/外沿收线确认/高位未收实际整链.py` | 5750 | 118 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/实际门禁.py` | 5423 | 127 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实体穿回再验/行情核验.py` | 4314 | 102 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/同价跨窗实际门禁.py` | 7661 | 165 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实证价带分档消融/研究库候选入口.py` | 2447 | 56 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/开发取证-归属后.py` | 4784 | 109 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/实际穿价反推观察起点/接回整链.py` | 4210 | 92 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/带内旧位真实穿越/开发对照.py` | 4110 | 100 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/剩余可达性.py` | 3756 | 74 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/取证.py` | 5933 | 133 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/影线共价/实际外沿/穿价选择.py` | 3557 | 84 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/实际门禁.py` | 5477 | 120 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/早段端点归属/早窗取证.py` | 5317 | 120 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/末轮实际触及/逐轮证据.py` | 5374 | 119 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/真实门禁上限/运行.py` | 9711 | 209 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/市场同价补窗.py` | 4008 | 86 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/短窗同段共价/研究库候选入口.py` | 4595 | 89 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/穿越后恢复/开发验证.py` | 3772 | 82 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/在场试价.py` | 5332 | 114 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/窗口主动回溯/实际分档.py` | 5851 | 125 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/开发取证.py` | 2692 | 68 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/第三轮越价再退/收线未回缺口.py` | 4352 | 101 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/当前段实际门禁.py` | 4202 | 85 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/研究库候选入口.py` | 4585 | 89 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺口外沿独立试价/跳空与同价计数.py` | 7051 | 145 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/候选窗检查.py` | 4635 | 93 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/缺观察窗补证/空头门禁.py` | 7755 | 171 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较早已确认的实际穿价/开发取证.py` | 3921 | 93 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/较近平台三轮退离/内部重选实际门禁.py` | 7267 | 153 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/代表价.py` | 1496 | 34 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/固定入口试验.py` | 8531 | 191 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT整库验收/空头独立复核/试验.py` | 4424 | 100 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/展示取证.py` | 2719 | 68 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/窗口接入.py` | 6964 | 132 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/行情入口.py` | 12893 | 275 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/DL阶段162例的行情入口.py` | 2033 | 55 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/两次突破间的回试是否守住原起动实体.py` | 1136 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/九十根边界仍是原走势还是已反收.py` | 2820 | 45 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从150版接续的行情选点与DL模块.py` | 3163 | 69 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从候选收线反推整理末根.py` | 7503 | 140 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从后次开盘价回溯完整的价外往返.py` | 3922 | 71 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从四个机器窗估算整理根数区间.py` | 5373 | 113 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/从整理末根逐次判断停止时点.py` | 6051 | 117 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/保持登记长短比例再学习共同起点.py` | 5005 | 75 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/入口按相对报价的成交方式分工.py` | 5953 | 104 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/前根已穿旧极值与末根仅影试的方向.py` | 621 | 11 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一价位持续试探的历史实价与机选窗对照.py` | 4434 | 74 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一未越报价前的首次推进与末根.py` | 1249 | 23 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同一结构多处截止学习共同起点.py` | 7030 | 113 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同价试探间隔能否容下九十根独立窗口.py` | 2731 | 42 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/同次启动先后穿过两道足长报价.py` | 2975 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/后续反向前核早动作的顺向收线.py` | 4106 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/启动后整理仍在随后单根内的末点评估.py` | 1113 | 18 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/固定候选中完整突破与冻结末端的对照.py` | 4187 | 78 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/固定候选至95阶段的入口与DL.py` | 1908 | 41 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/基于固定入口的独立选点评分.py` | 2054 | 30 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/将行情累计状态还原为逐根概率.py` | 3986 | 75 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/左试价来路低点与第九十根归属.py` | 4700 | 75 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/把合并后的早次突破与旧收盘外沿及本次回试对齐.py` | 3272 | 58 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/按持续位移定位冻结历史动作.py` | 6275 | 119 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/推进确认收线与既有父窗外沿.py` | 3132 | 50 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/整图定位整理末根与评估收线.py` | 5994 | 126 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧区间双侧穿越与随后跳离的候选排序.py` | 3153 | 58 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧外沿在当前之前或之后的首次实体突破.py` | 3800 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧报价突破后穿过整段高低再失守.py` | 1631 | 31 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/旧突破区间在末根首次完全失守.py` | 1011 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/未越同价前的独立回试是否完成.py` | 669 | 15 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/末根连续影试区间外沿后仍收回.py` | 894 | 16 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核对换选后的真实下游.py` | 3442 | 56 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核末根未过九十根外沿的真实下游.py` | 6395 | 81 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核短窗起点的两次收盘与来路交易区间.py` | 6687 | 113 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核重复起算新收线的全链实际分级.py` | 8389 | 114 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核验162例阶段目标与逐层实绩.py` | 6850 | 142 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/核验自动DL.py` | 5145 | 124 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/检查较晚突破后的新价回测.py` | 4451 | 79 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/比较全收线候选.py` | 5058 | 100 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/独立核跨九十根同价试探到当前收线.py` | 4059 | 62 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/用整张图的前后状态定位评级时点.py` | 4109 | 81 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/短暂回到报价内后是否仍属早次突破.py` | 3838 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/第一次影试与后续收过外沿的动作归属.py` | 4221 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/第二根回落后第三根能否成为独立收线.py` | 4101 | 68 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/累计推进父窗确认的真实下游.py` | 3779 | 57 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/较晚整根跳过原反应窗的外沿.py` | 3666 | 53 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证两次突破之间的新层根数.py` | 3313 | 68 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证跨日无实体的时点.py` | 2300 | 45 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/180例_DL逐层优化/验证首次启动的三根判定收线.py` | 3435 | 71 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/两个模块配对.py` | 2470 | 42 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/同一入口的联合研究推理.py` | 5001 | 103 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/77例支线的LK价位对齐与SF父窗独立组装/复算受影响依赖.py` | 6244 | 83 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL以已有父窗排序选同段比较点/先筛位置再取首选.py` | 4348 | 80 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL以已有父窗排序选同段比较点/比较排序与全池.py` | 3618 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/同侧退回研究入口.py` | 962 | 26 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/时序与整例核对.py` | 5191 | 97 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/穿带后的反弹归属.py` | 5057 | 95 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL同价触及的来向与退离时刻/逐次确认.py` | 1697 | 37 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL所有足长窗与实际第九十根分开核验/市场输入的联合核验与自动回执.py` | 2891 | 47 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL所有足长窗与实际第九十根分开核验/第九十根和足长窗的联合否决.py` | 7063 | 119 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL按交易日的成交量与下跌来路/同窗各交易日的层位对照.py` | 8585 | 155 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/旧区外往返研究入口.py` | 2125 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/旧区外返回.py` | 2328 | 56 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL旧箱以外的往返和重建/触价保护支线独立核验.py` | 5452 | 101 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL核对实际撑过九十根的区间/实际计数窗归属.py` | 6083 | 92 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL第一次止跌与反弹的顺序/事件核查.py` | 3562 | 79 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/单根已越价位研究入口.py` | 1659 | 29 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/复核实际动能调用及末根分组.py` | 5652 | 80 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DN单根收线留在已越障碍外的距离/已越报价与收盘回吐.py` | 5388 | 104 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py` | 6437 | 153 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK同来源模板同时贴合整段与局部/同来源两种选例与冻结行情票.py` | 5080 | 80 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK完整曲线_同来源正反形态比较/完整轮廓对照.py` | 7679 | 134 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK尾部实体集中段独立定位/实体中点分段.py` | 4695 | 107 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/价位对齐的轮廓比较.py` | 6410 | 101 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/原等级覆盖与共识配对.py` | 2997 | 45 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/同模板复核研究入口.py` | 1971 | 42 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK相同正反模板的轮廓与回撤事实/形态与数值同源正反对照.py` | 8210 | 131 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT与LK_正式基线单因素/正式入口无改动核验.py` | 8592 | 180 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT两次未及以前的同段测试/pt_membership_market.py` | 1985 | 41 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT两次未及以前的同段测试/pt_membership_runtime.py` | 2777 | 48 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT旧反应在所选价带越线后的有效性/pt_selected_band_reset.py` | 1167 | 24 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/pt_market_departure.py` | 1064 | 30 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/pt_return_retest.py` | 2563 | 51 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT穿回旧价带后的重新测试/完整离带.py` | 1358 | 35 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY同次启动的价带与整理后两次反向收线/相邻试价的市场模块.py` | 1420 | 37 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/初排名与同次启动.py` | 2978 | 47 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/同根方向及越界确认.py` | 4514 | 88 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/同段次根选择与逐例计分.py` | 6711 | 128 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/方向确认真实依赖核对.py` | 5171 | 77 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_73例支线的同次启动与评估收线/方向确认研究入口.py` | 2568 | 44 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_内沿与外侧旧高的两道障碍/outer_clock.py` | 3334 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_反向候选能否收复前一次启动/启动逆侧的逐根核对.py` | 4161 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_否决与继续的候选监督/冻结配对.py` | 4485 | 97 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_回踩再创新高与未触发后反向跳离/两个动作的市场角色.py` | 6968 | 139 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_固定所选收线比较双向/同根方向.py` | 3948 | 90 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_对称化方向评分/核验方向对称评分.py` | 4751 | 96 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_早次穿出后返回旧价带/clock_return_runtime.py` | 1326 | 28 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/公共入口_早次穿出后返回旧价带/回踩事件.py` | 3583 | 72 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/band_paths.py` | 2848 | 69 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_ranges.py` | 2498 | 59 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_visits.py` | 1320 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/boundary_visits_history.py` | 1336 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/confirmed_displacement.py` | 3033 | 84 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/counted_membership.py` | 1863 | 39 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/detached_range.py` | 2472 | 70 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/first_gapped_swing.py` | 1329 | 35 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/fresh_balance.py` | 2307 | 59 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/impulse_terminal.py` | 2142 | 64 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/level_bands.py` | 808 | 23 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/level_bands_history.py` | 835 | 23 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v10.py` | 487 | 11 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v11.py` | 738 | 25 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v13.py` | 908 | 24 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v14.py` | 2317 | 60 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v15.py` | 798 | 17 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v20.py` | 1542 | 42 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v22.py` | 528 | 13 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v23.py` | 1218 | 36 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v25.py` | 567 | 12 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v26.py` | 1335 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v3.py` | 3320 | 84 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v37.py` | 656 | 17 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v4.py` | 1172 | 28 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v42.py` | 712 | 22 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v45.py` | 1350 | 36 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v48.py` | 1521 | 39 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v49.py` | 780 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v5.py` | 1619 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v51.py` | 814 | 18 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v54.py` | 952 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v55.py` | 530 | 11 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v57.py` | 618 | 17 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v7.py` | 1141 | 28 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v8.py` | 1123 | 30 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/market_events_v9.py` | 1923 | 53 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/outer_launch_protected.py` | 2473 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/price_layer.py` | 2362 | 56 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/range_continuity.py` | 2808 | 64 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/resumption_outer.py` | 1563 | 40 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_break.py` | 2349 | 64 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_break_retest.py` | 2422 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_pending_relative.py` | 1621 | 44 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/swing_reclaim.py` | 1763 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/terminal_launch.py` | 2226 | 67 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/公共入口_收线验证/held_outer_clock.py` | 1327 | 32 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/公共入口_收线验证/held_outer_clock_revisited.py` | 707 | 17 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/accepted_short_balance_clock.py` | 1922 | 50 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/choose_held_impulse.py` | 764 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/connected_old_box.py` | 1514 | 39 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/earlier_stronger_departure.py` | 1241 | 33 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/failed_spike_pending.py` | 972 | 24 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/forward_displacement.py` | 1641 | 45 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/gap_is_continuation.py` | 1608 | 40 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/market_runtime.py` | 8505 | 171 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/outer_close_clock.py` | 5632 | 143 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/pending_after_full_reset.py` | 1143 | 28 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/pending_edge_side.py` | 1208 | 25 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/prepared_before_dislocation.py` | 1400 | 39 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/rejected_launch_pending.py` | 1585 | 35 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/short_balance_grade.py` | 1270 | 28 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/terminal_pullback_side.py` | 1060 | 27 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/weak_terminal_followthrough.py` | 776 | 21 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/从完整摆动提名中排前三个起点.py` | 5800 | 96 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/其余行情选点.py` | 3744 | 68 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/原始行情推理.py` | 5169 | 94 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/同区往返的源外技术验证.py` | 6016 | 116 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/同次启动共同选点.py` | 3789 | 71 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定分母计分.py` | 3107 | 56 | executed,read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/固定行情入口的六维输出.py` | 5091 | 84 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/宽窄窗各自是否完成本次压力的往返.py` | 3951 | 63 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/已完成摆动归属.py` | 6793 | 125 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/市场选点前半段.py` | 3239 | 66 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/按当次两次实际退离幅度核前一摆.py` | 4452 | 71 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/旧层脱离到当前新价位的最大根数.py` | 4439 | 77 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/未完成回落的当前外沿测试与过去动作.py` | 5476 | 86 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/未完成外沿试探的研究入口.py` | 2622 | 54 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/核对同启动选点.py` | 2199 | 38 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/检验版本封存.py` | 2767 | 62 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/研究范围.py` | 720 | 16 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/确认两次真实测试能否跨满九十根.py` | 2575 | 47 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/纯行情整链.py` | 2758 | 49 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/跨九十根同价往返的行情构件.py` | 2538 | 50 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/末根机会_早次准备反向失守后回到原区间/原准备失守与末根收复.py` | 4310 | 72 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/正确入口下同时校正PT与LK初判的真实可达性/正确入口的双项条件运行.py` | 9667 | 147 | executed,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/LK同父窗末次回撤/lk.py` | 1844 | 36 | executed,validation |

### external_data

| 绝对路径 | bytes | 行数 | 访问证据 |
|---|---:|---:|---|
| `/Users/stone/Documents/Work/交易体系研究/协调/20261128_GT正式LK/发布封存.json` | 106330 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261201_DL成交中心归属/回摆短端权重.json` | 6706 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/GT完整复算验收.json` | 308485 | — | read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/release.json` | 356904 | — | read |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/候选冻结.json` | 751 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/门禁依赖.json` | 555 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/release.json` | 367067 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/发布封存.json` | 117015 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/发布封存.json` | 111464 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/合并-双肩交叉确认/模型.json` | 12979 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT持续目标/同段归属/补证规则封存.json` | 207818 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL所有足长窗与实际第九十根分开核验/按冻结来源的交易日判读系数.json` | 16700 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/no_both/development.joblib` | 163152 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/no_both/fold-0.joblib` | 134605 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/no_both/fold-1.joblib` | 155684 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/no_both/fold-2.joblib` | 148030 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/no_both/fold-3.joblib` | 156737 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/DL直接启动量与旧评级依赖/spec.json` | 120349 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/development.joblib` | 141200 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/fold-0.joblib` | 93133 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/fold-1.joblib` | 129732 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/fold-2.joblib` | 130718 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/fold-3.joblib` | 125505 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK固定14事实浅层分级/spec.json` | 3020 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK市场父窗绑定实际价带/training_development.json` | 401360 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK市场父窗绑定实际价带/training_fold-0.json` | 204267 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK市场父窗绑定实际价带/training_fold-1.json` | 330065 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK市场父窗绑定实际价带/training_fold-2.json` | 338474 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK市场父窗绑定实际价带/training_fold-3.json` | 329755 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/partial15/development.joblib` | 153280 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/partial15/fold-0.joblib` | 104093 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/partial15/fold-1.joblib` | 142292 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/partial15/fold-2.joblib` | 139118 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/partial15/fold-3.joblib` | 139025 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK当前市场AB部分观测对照/spec.json` | 23580 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/development.joblib` | 118982 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/fold-0.joblib` | 102115 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/fold-1.joblib` | 104474 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/fold-2.joblib` | 114900 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/fold-3.joblib` | 107607 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C浅层森林/spec.json` | 3216 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/all_market/development.joblib` | 132462 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/all_market/fold-0.joblib` | 104235 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/all_market/fold-1.joblib` | 107234 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/all_market/fold-2.joblib` | 122300 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/all_market/fold-3.joblib` | 118847 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK独立C训练父窗对齐/spec.json` | 3872 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/development.joblib` | 2725 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/fold-0.joblib` | 2658 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/fold-1.joblib` | 2457 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/fold-2.joblib` | 2323 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/fold-3.joblib` | 2390 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/LK首次启动前截止/spec.json` | 1206 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT两次未及以前的同段测试/源外系数与完整开发系数.json` | 4301 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/development.joblib` | 4620 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/fold-0.joblib` | 4553 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/fold-1.joblib` | 4352 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/fold-2.joblib` | 4218 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/fold-3.joblib` | 4285 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/PT评级去直接启动特征/spec.json` | 1486 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/SF用一级结构训练整窗内的最高动作分/最高动作分_development.json` | 3380 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/SF用一级结构训练整窗内的最高动作分/最高动作分_fold-0.json` | 3264 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/SF用一级结构训练整窗内的最高动作分/最高动作分_fold-1.json` | 3086 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/SF用一级结构训练整窗内的最高动作分/最高动作分_fold-2.json` | 2945 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/SF用一级结构训练整窗内的最高动作分/最高动作分_fold-3.json` | 3011 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/development-matched-grade.joblib` | 3379 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/fold-0-matched-grade.joblib` | 3192 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/fold-1-matched-grade.joblib` | 3111 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/fold-2-matched-grade.joblib` | 2977 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/fold-3-matched-grade.joblib` | 3044 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY十二候选前置排序2x2/spec.json` | 101285 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/development_prior11_LR_aligned.joblib` | 3200 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/fold-0_prior11_LR_aligned.joblib` | 3013 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/fold-1_prior11_LR_aligned.joblib` | 2932 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/fold-2_prior11_LR_aligned.joblib` | 2798 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/fold-3_prior11_LR_aligned.joblib` | 2865 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/TY固定观测分级器2x2/spec.json` | 202769 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/development.joblib` | 90164 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/fold-0.joblib` | 85985 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/fold-1.joblib` | 87928 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/fold-2.joblib` | 87858 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/fold-3.joblib` | 88021 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口几何反应价距离_单位化并列/spec.json` | 179961 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口显式候选方向/development.joblib` | 89565 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口显式候选方向/fold-0.joblib` | 84234 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口显式候选方向/fold-1.joblib` | 87377 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口显式候选方向/fold-2.joblib` | 87291 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/入口显式候选方向/fold-3.joblib` | 87470 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/band_paths_parameters.json` | 957 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/counted_membership.joblib` | 137419 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/price_layer_parameters.joblib` | 204505 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/range_continuity_parameters.joblib` | 276073 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/发布封存.json` | 204822 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/全收线定位_a58a56f72d10dee27899887cac62876b7e2966d3d43f0f010889129b0df0264c.joblib` | 86208 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/全收线定位_b0144be05383336f2bd163aebe25d2d8b14729b6f3deaee4970c20943a01ccea.joblib` | 81056 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/全收线定位_bf33786b73713930e7c16ebcd71e82e4333837434f010c6b3fc7cad0ae0c72fe.joblib` | 85600 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/全收线定位_fa395c582b81c9bfe7edc1a9dbdc247b8b641ca218c38695048b59217520f00e.joblib` | 85616 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/启动内三票_a58a56f72d10dee27899887cac62876b7e2966d3d43f0f010889129b0df0264c.joblib` | 354002 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/启动内三票_b0144be05383336f2bd163aebe25d2d8b14729b6f3deaee4970c20943a01ccea.joblib` | 338738 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/启动内三票_bf33786b73713930e7c16ebcd71e82e4333837434f010c6b3fc7cad0ae0c72fe.joblib` | 352930 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/启动内三票_fa395c582b81c9bfe7edc1a9dbdc247b8b641ca218c38695048b59217520f00e.joblib` | 354610 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/新来源完整开发定位与起点参数.joblib` | 748387 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/冻结的旧训练参数/父窗和轮廓.joblib` | 1376550 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/跨九十根的独立构件/全开发两侧提名.joblib` | 309585 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/DL九十根单路回放/development.joblib` | 2897 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/DL九十根单路回放/fold-0.joblib` | 2897 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/DL九十根单路回放/fold-1.joblib` | 2897 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/DL九十根单路回放/fold-2.joblib` | 2897 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/DL九十根单路回放/fold-3.joblib` | 2897 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/前置修正组合回放/development.joblib` | 181440 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/前置修正组合回放/fold-0.joblib` | 118295 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/前置修正组合回放/fold-1.joblib` | 162102 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/前置修正组合回放/fold-2.joblib` | 161085 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/前置修正组合回放/fold-3.joblib` | 165778 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/动能实体与回吐/development.joblib` | 2203 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/动能实体与回吐/fold-0.joblib` | 2203 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/动能实体与回吐/fold-1.joblib` | 2203 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/动能实体与回吐/fold-2.joblib` | 2203 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/动能实体与回吐/fold-3.joblib` | 2203 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/整理中断与承接/原始行情分档回放/development.joblib` | 13524 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/整理中断与承接/原始行情分档回放/fold-0.joblib` | 11649 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/整理中断与承接/原始行情分档回放/fold-1.joblib` | 13256 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/整理中断与承接/原始行情分档回放/fold-2.joblib` | 13122 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/整理中断与承接/原始行情分档回放/fold-3.joblib` | 13189 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/父结构独立退离与前置否决/development-折外选价及分级.joblib` | 158006 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/父结构独立退离与前置否决/fold-0-折外选价及分级.joblib` | 131347 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/父结构独立退离与前置否决/fold-1-折外选价及分级.joblib` | 140122 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/父结构独立退离与前置否决/fold-2-折外选价及分级.joblib` | 143988 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/父结构独立退离与前置否决/fold-3-折外选价及分级.joblib` | 153559 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/development-facts.joblib` | 2001 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/development-with_contour.joblib` | 9681 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-0-facts.joblib` | 2001 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-0-with_contour.joblib` | 9681 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-1-facts.joblib` | 2001 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-1-with_contour.joblib` | 9681 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-2-facts.joblib` | 2001 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-2-with_contour.joblib` | 9681 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-3-facts.joblib` | 2001 | — | read,validation |
| `/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/连续性核验/释放可评与止步/fold-3-with_contour.joblib` | 9681 | — | read,validation |

### repository

| 绝对路径 | bytes | 行数 | 访问证据 |
|---|---:|---:|---|
| `/Users/stone/Code/github/stone0090/zq-trade/core/__init__.py` | 2681 | 86 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/__init__.py` | 0 | — | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/contour.py` | 18374 | 505 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/momentum.py` | 17559 | 407 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/platform.py` | 32063 | 725 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/release.py` | 14598 | 347 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/scorer.py` | 33967 | 773 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/squeeze.py` | 16433 | 414 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/structure.py` | 13924 | 335 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/analyzer/structure_cycles.py` | 18965 | 347 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/data/__init__.py` | 0 | — | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/data/fetcher.py` | 53709 | 1401 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/decision.py` | 16491 | 307 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/gt_platform_evidence.py` | 7084 | 143 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/platform_evidence.py` | 1578 | 26 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/release_evidence.py` | 8389 | 144 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/serializer.py` | 2898 | 104 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3.py` | 22473 | 447 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_context.py` | 2200 | 54 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_momentum.py` | 19843 | 414 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_platform.py` | 9369 | 183 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_release.py` | 13988 | 277 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_runtime.py` | 8987 | 176 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_structure.py` | 33881 | 692 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/teacher_v3_terminal.py` | 4112 | 78 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/types.py` | 12438 | 314 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/utils/__init__.py` | 0 | — | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/core/utils/helpers.py` | 4434 | 154 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/gt_rating_173.py` | 893 | 23 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/evaluate_v3_frozen.py` | 4814 | 117 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/gt_development_scope.py` | 1879 | 40 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/__init__.py` | 76 | 1 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/audit.py` | 8177 | 133 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_cohort_coverage.py` | 2670 | 43 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_measured_gate.py` | 2352 | 29 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_parent_span.py` | 1720 | 29 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_parent_span_benchmark.py` | 8938 | 106 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_reaction_price_tie.py` | 3697 | 59 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/clock_reaction_price_tie_benchmark.py` | 12215 | 122 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/contracts.py` | 5689 | 122 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_context_roles.py` | 1442 | 20 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_feature_scope.py` | 1844 | 38 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_feature_scope_benchmark.py` | 12109 | 117 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_preserved_veto.py` | 1690 | 34 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dl_same_band_bridge.py` | 6496 | 82 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/dn.py` | 2072 | 33 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/entry_assessment.py` | 3692 | 66 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/facts.py` | 4305 | 83 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk.py` | 2976 | 52 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_ab_market_retention.py` | 9939 | 119 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_ab_partial_runtime.py` | 3567 | 70 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_c_evidence.py` | 1564 | 30 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_c_runtime.py` | 1838 | 34 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_close_path.py` | 1777 | 36 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_departure_cutoff.py` | 5481 | 79 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_departure_cutoff_benchmark.py` | 7906 | 88 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_head_center_shift.py` | 2427 | 30 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_observation.py` | 4884 | 81 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_partial.py` | 2844 | 60 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_posthead.py` | 2461 | 43 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_prelaunch.py` | 8754 | 143 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_saved_candidate.py` | 2597 | 54 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/lk_shallow_runtime.py` | 831 | 17 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/locator_relative.py` | 6998 | 112 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_anchor.py` | 2932 | 58 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_market_pool.py` | 2218 | 27 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_pairwise.py` | 4336 | 75 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_pt_reactions.py` | 3639 | 67 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_recurrence.py` | 3715 | 71 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/parent_selection.py` | 5060 | 92 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt.py` | 4516 | 79 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_episodes.py` | 3062 | 51 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_grade.py` | 643 | 17 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_input_producer.py` | 3483 | 56 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_market_input.py` | 3931 | 46 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_market_pool.py` | 2108 | 38 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_policy.py` | 1688 | 31 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_pool.py` | 3672 | 75 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_candidates.py` | 5876 | 91 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_candidates_runtime.py` | 507 | 15 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_reaction_numeric.py` | 2780 | 54 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_retained_body.py` | 2865 | 50 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_retained_witness.py` | 4796 | 82 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_signed_input.py` | 4147 | 71 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_signed_runtime.py` | 4316 | 75 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/pt_witness_binding.py` | 4649 | 61 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime.py` | 2284 | 49 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v10.py` | 2051 | 42 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v11.py` | 2078 | 40 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v12.py` | 938 | 26 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v13.py` | 1614 | 33 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v14.py` | 2048 | 34 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v2.py` | 2375 | 47 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v3.py` | 1585 | 42 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v4.py` | 848 | 21 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v5.py` | 1497 | 39 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v6.py` | 1640 | 39 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v7.py` | 1359 | 26 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v8.py` | 1577 | 37 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/research_runtime_v9.py` | 1145 | 28 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/retained_trial_runtime.py` | 1319 | 19 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/sf.py` | 2921 | 50 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty.py` | 872 | 20 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_candidates.py` | 3913 | 37 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/modular_v5/ty_classifier.py` | 3359 | 51 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_candidate_replay.py` | 6900 | 143 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_entry_benchmark.py` | 3808 | 85 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_entry_events.py` | 5240 | 116 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v3_event_locator.py` | 3868 | 87 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_adverse_gap_evidence.py` | 3973 | 73 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_attention_confidence.py` | 4698 | 94 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_close_transition.py` | 2824 | 78 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_diagnostic.py` | 5358 | 106 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_band_recovery_quality.py` | 6210 | 124 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_bound_excursion_replay.py` | 6938 | 142 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_boundary_replay.py` | 5351 | 108 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_break_and_reclaim.py` | 3643 | 79 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_conditional_market_replay.py` | 3943 | 74 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_conditional_watch.py` | 6632 | 127 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_excursion_band_rank.py` | 5493 | 102 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_gap_market_replay.py` | 3738 | 74 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_joint_replay.py` | 10074 | 176 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_legacy_parent_choice.py` | 3969 | 87 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_momentum_bodies.py` | 5513 | 111 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_momentum_market_replay.py` | 3191 | 65 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_nested_pt_supervision.py` | 6223 | 113 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_ninetieth_bar.py` | 5360 | 102 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_observation_path.py` | 4875 | 90 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_onset_rank.py` | 7029 | 151 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_parent_excursions.py` | 10076 | 206 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_parent_trial.py` | 8202 | 174 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_prior_release.py` | 7169 | 150 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_adjustment.py` | 5343 | 106 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_eligibility.py` | 3080 | 59 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_stage_trial.py` | 5516 | 122 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_release_stop_replay.py` | 6487 | 114 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_shoulder_waveform.py` | 5761 | 116 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_terminal_span.py` | 4956 | 92 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_upper_edge_witness.py` | 4854 | 95 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/scripts/v3_benchmark/v5_witness_market_replay.py` | 6109 | 119 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/__init__.py` | 0 | — | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/config.py` | 2694 | 50 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/__init__.py` | 0 | — | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/gt_holdout.py` | 4565 | 103 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/market_clock.py` | 4225 | 80 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/normal_quotes.py` | 4314 | 72 | executed,read,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/opportunity_horizon.py` | 10864 | 175 | executed,validation |
| `/Users/stone/Code/github/stone0090/zq-trade/web/services/research_quotes.py` | 9492 | 135 | executed,validation |

### other_external_data

| 绝对路径 | bytes | 行数 | 访问证据 |
|---|---:|---:|---|
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/estimator.css` | 11402 | — | read |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/features.css` | 2484 | — | read |
| `/Users/stone/.local/share/zq-trade/gt173/packages/sklearn/utils/_repr_html/params.css` | 3957 | — | read |

## 下一步迁入 core/rating_engine/

- 先迁入实际执行的基础 runtime、封存模型和 JSON，保留来源 SHA 与许可证；不要复制整个 release 文件集。
- 第三方依赖按版本封存运行环境，区分自研逻辑与依赖包，避免机械复制整个 packages 目录进 core。
- 按上述真实安装顺序拆解 DL/PT/LK/SF/TY/DN 模块，显式传递依赖，替换 install/bind、runpy 与绝对路径。
- 保留 hourly 输入摘要、方向、截止 bar 与六维止步语义；黄金工具对 243 条全量冻结输入复算。
- 特例字段与人工 adjudication 独立验收；人工覆盖不能当成原 worker 自然输出。
- 保留 basis worker 的观测契约和原方法 globals，先做 parity 再切换入口；下一里程碑统一处理仓库旧脚本失配。
- 观察闭包随样本和分支变化；迁入前扩展全量/边界覆盖，保留严格 release 校验，不扩大两项例外。
