# ZQ-Trade 晨间交付简报｜2026-12-14

**开工顺序**：在 8000 确认并核销 4 例 → 裁决 Batch 1 遗留和 600535 → 评审 TGLS 的备选绑定与重封证据。36 条存疑已完成取证，当前分类为建议核销 4 例、疑似引擎缺陷 15 例、待人工裁决或补证 17 例。

## 1. Master 已落地交付与 8000 线上状态

- GT 库「全部 (336)」计数 UI 已入 Master 并已重启发布到本机 `8000`（`/annotations` 实测渲染 `全部 (336)`，`allScopeCount = 336`）。GT 首屏合计库内和测试集样本，测试集页面显示自身总数，导入或移除成功后刷新；计数回归 28 项通过。[首屏模板](../web/templates/stock_list.html#L49)
- P0 已归档为 `2026-12-14-p0-phase3-vendor-reseal`。最终候选原生回执 336/336、入库投影 243/243、详情取证 8/8 均零差异，隔离 18080 已实测切库与回退。归档记录的 8000 在线评级版本为 `ac2ef26f108e`，后续 GT 诊断沿用同版，两项隔离实验均未部署。[归档验收](../openspec/changes/archive/2026-12-14-p0-phase3-vendor-reseal/verification.md)
- `attention-v5` 日历容量、取证器与七例影子重测已落地，产品仍未接入。[重测记录](../openspec/changes/add-attention-v5-structure-watch/shadow_eval_7.md)
- PT 独立回放已落地，默认严格验签并只读打开 SQLite。300140/TGLS 冒烟 2/2，相对 `ac2ef26f108e` 零差异。[回放脚本](../scripts/replay_pt_acceptance.py)
- Batch 2–5 诊断和两条独立 PT 提案已入 Master。[研发问题清单](../openspec/BACKLOG.md) · [300140 提案](../openspec/changes/fix-pt-300140-unbounded-recovery/proposal.md) · [TGLS 提案](../openspec/changes/fix-pt-tgls-envelope-structure/proposal.md)

## 2. 36 条 GT 存疑全盘清底

| 批次 | 本轮仍存疑 | 建议 accurate | 疑似引擎缺陷 | 待人工裁决或补证 |
| --- | ---: | --- | ---: | ---: |
| [Batch 1 PT](../openspec/changes/unify-gt-structure-rating/batch1_pt_diagnosis.md) | 5 | 0 | 2 | 3 |
| [Batch 2 PT](../openspec/changes/unify-gt-structure-rating/batch2_pt_diagnosis.md) | 5 | 0 | 4 | 1 |
| [Batch 3 LK](../openspec/changes/unify-gt-structure-rating/batch3_lk_diagnosis.md) | 10 | 0 | 4 | 6 |
| [Batch 4 DL 与备注](../openspec/changes/unify-gt-structure-rating/batch4_dl_notes_diagnosis.md) | 9 | 2（300822、FOXA） | 3 | 4 |
| [Batch 5 SF/TY](../openspec/changes/unify-gt-structure-rating/batch5_sf_ty_diagnosis.md) | 7 | 2（TVTX、TDAY） | 2 | 3 |
| 合计 | **36** | **4** | **15** | **17** |

Batch 1 原为 8 例，002429、FLEX、002459 已经 8000 核销，存疑由 39 降至 36，准确由 121 增至 124。表中 36 例仍保留 `doubtful`。NMAX 计入引擎调查，其 SF 分歧另交人工裁决，汇总只计一次。

### 疑似引擎缺陷（15 例）

| 批次 | 样本 | 优先核查 |
| --- | --- | --- |
| 1 | 300140 | 原带未完成穿越恢复，短窗仍继承 PT=B |
| 1 | TGLS | 局部价带借长包络取得资格，核对同结构归属与独立轮次 |
| 2 | 600831 | 优先查启动前触点是否混入 TY 窗，排除后恢复仅剩一轮 |
| 2 | NMAX | 密集触点是否合并为一轮，穿越后恢复是否足以放行 |
| 2 | 002877 | 前三轮集中，核查间距是否支持从 A 降 B |
| 2 | BWA | 实体穿越后轮次偏密，核查 PT 档位，LK 止步另有依据 |
| 3 | 603168 | LK 选窗提前，核查大幅波动及急回落是否应使 A 降档 |
| 3 | 688213 | LK 末段剧烈往返仍判 A，B/C 需要裁决 |
| 3 | 603656 | LK 初判及合并均为 B，核查后置否决为何改 C |
| 3 | TBCH | 优先查 DL 是否混用旧宽箱和近期紧密段 |
| 4 | 600521 | 优先查 DL 是否跨已释放旧段借长 |
| 4 | 000887 | 优先查正式 PT 高带绑定及同窗有效轮次 |
| 4 | 601666 | 区分 DL 边界或展示根数问题与评级问题 |
| 5 | SMMT | 核查短暂越线回箱是否被计成 SF 先行释放 |
| 5 | 300162 | 核查 DL/PT/LK 放行后 SF 观察资格为何取消 |

### 人工裁决或补证（17 例）

- **Batch 1**：603898 确认人工价带和跨尺度回访能否独立计轮。POWI 确认后两次回访是否独立及 K279 的角色。GHM 补人工价带、外带第三轮及老师原评入口。
- **Batch 2**：002044 确认是否采用 4.62 一带，以及 K133 穿越后的恢复是否支持 PT=B。另请裁决已计入缺陷组的 NMAX，确认 K494–495 是否属于同一次首次突破及延续。
- **Batch 3**：CTRI 看末段收敛能否抵消单根大波动。SNOW 看右侧回撤是否仍有节奏。TRMB 补正式 LK 窗，确认右肩是否重稳。300529 定性 K219–220 属于右肩修复还是启动。RUN 区分轮廓破坏和启动准备不足。000539 补人工 LK=A 对应的承接波段。
- **Batch 4**：300346 举证 K188 以前能否并入同一顶台。600863 确认此前平台与高位折返是否同一做空结构。603233 先定多头守底或向下破位。WLY 先定首次突破、回踩再启动或当前跳空的评估入口。
- **Batch 5**：MDXG 确认连续外收后回箱是否构成独立先行释放。EFOR 确认反向实体往返是否应使 TY 从 A 降 B。600535 同段低带复算支持三轮及 PT=B，裁决剩余三根调整应记 TY=C 还是不适用。

## 3. attention-v5 影子重测

- 接入交易所日历容量与取证器后，**0/7 升档**。TBCH、TGLS 保持 `week`，其余保持 `other`。个股停复牌尚未核验。
- FLEX 的短窗最多 1 轮，已可排除「等待第三轮」。其余缺证按原表保留。
- 合成正反例通过，覆盖发育容量门槛和成熟结构破位否决。当前结果无交易与通知资格，尚未接入产品。[七例重测与合成对照](../openspec/changes/add-attention-v5-structure-watch/shadow_eval_7.md)

## 4. 两条隔离分支实验

| 分支与提交 | 结果 | 决策 |
| --- | --- | --- |
| `fix/pt-300140-unbounded-recovery` · `c95ac365` | K229 做空原高带恢复失败，候选转向同段备选，头三维为 S/A/A。两轮均输出 S/A/A/2nd/A/A，相对冻结参考 S/B/B/2nd/A/A，PT、LK 各退一项，保护对照零退步。 | 已触发两轮止损，不建议合入。提交已落定至该分支，临时 worktree 已清理。 |
| `fix/pt-tgls-envelope-structure` · `c71dab4f` | K337 做多由 S/A/A/2nd/C/不适用 → S/C/A/不适用/不适用/不适用。首轮改善/退步 1/0。fixed33 整例 25/33（0/0），independent60 整例 52/57（0/0）。 | 待补有效备选绑定、固定入口全量对比及重封评审。提交已落定至该分支，临时 worktree 已清理。 |

TGLS 的 38.622–38.922 备选虽有 K239 触价，同中心常规带缺少早段反应，候选用双带归属检查否决。该假设仍需训练对照，本轮全量应用测试有 3 个封存摘要校验失败断言，涉及 `short_platform.py`。两项实验均未合并或部署。

## 5. 明早一键决策与启动入口

1. **核销 4 例**。打开 [8000 GT 库](http://localhost:8000/annotations)，按「结果存疑」和代码定位，核对冻结图与当前评级后在复核面板标为「结果准确」，逐例回读状态并保留原备注及复核历史。
   - **300822、FOXA**：启动前有效整理分别为 47 根、89 根，均不足 90 根。
   - **TVTX**：局部持续推进、独立回区和再次启动支持 SF=2nd。
   - **TDAY**：标准 TY 需要四根，现为三根，支持 TY=C、DN 不适用。
2. **优先人工裁决**。先处理 Batch 1 的 **603898、POWI、GHM**，逐例补齐价带、轮次或原评入口。接着处理 **600535** 的 TY=C 与不适用分歧，再确认 **002044** 的正式支撑和穿越恢复口径。以上从汇总表进入对应诊断。
3. **TGLS 合入评审**。先确认隔离提交 `c71dab4f`，补一组含有效备选的完整重新绑定与训练对照，完成全量固定入口比较。随后重封并重跑应用测试、OpenSpec 严格检查和留出回放，核对定向改善和保护例，再决定是否合入。[TGLS 提案](../openspec/changes/fix-pt-tgls-envelope-structure/proposal.md) · [PT 回放脚本](../scripts/replay_pt_acceptance.py)

切换新会话或执行 `/compact` 后，可从[研发问题清单](../openspec/BACKLOG.md)与本简报接续。
