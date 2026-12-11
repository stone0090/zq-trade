# 平台独立测试事件：待核验的数据表示

本文件是下一阶段的证据接口方案，不是已生效的事件评分规则。当前 `decision-contract-v2` 仍使用历史点计数；标准仓位策略 `standard-source-qualified-v4` 执行必要条件 C 否决、缺项等待及下述释放证据保护。不以本事件方案改变 PT 等级或交易提醒条件。老师课程中未给出精确截止时间的案例不得进入盲测；突破后的涨幅也不构成入场时正例。

## 坐标与来源

所有边界使用 `input_evidence.dataset.bars[].id`，从 0 开始，相对于整份冻结小时 K 线。现有 PT touch_points 使用结构内相对索引，需要加 DL.structure_start_idx 后再对照原始数据。保留旧点计数用于差异比较，不能直接把每个点转成已确认独立事件。

## 事件字段

每个事件记录：`id`、`start_bar`、`end_bar`、`contact_bars`、`platform_price`、`platform_side`（resistance/support）、`body_cross_bars`、`shadow_cross_bars`、`reaction_interval`、`adjustment_before`、`independence_status`（unverified/verified/rejected）、`review_source`（video/time/manual_GT）、`rule_version`。

相邻测试之间另存一条边：`previous_event_id`、`next_event_id`、`adjustment_interval`、`has_adjustment`（true/false/null）、`verification_source`。null 表示尚无核验证据。连续接触可能属于一个事件，是否独立需要调整结构证据；两根连续靠近平台的 K 线不能仅因计数为 2 就宣告两次独立测试恢复。

研究侧 `STD-PT-01`（第13课646–706s）区分了标准绘线与需经验的绘线穿实体处理。本软件未独立复核原声。未来表示须区分 `line_drawing_body_cross_bars`（所选线与实体相交）与 `price_breach_events`（价格越过此前定义平台的事件），分别保留定义、时序及核验来源。绘线例外不能证明价格破位后已有两次独立恢复；恢复事件与中间调整仍需单独核验。

观察类型另存 `observation_type`（near_line/contact/turn/reaction/ignored_crossing）。near_line 只说明接近价格，不证明转折、反应或有效测试；`turn_interval` 和 `reaction_interval` 保存反应边界，`valid_test` 使用 true/false/null 表示按指定模式规则核验后的结论。接触、转折、反应和有效性分开记录，避免重复计数或把价格接近程度当作交易含义。

课程协调补充的意图模式证据：第14课 1400.55–1548.55s，课件与转写交叉核对，关键位要求3次以上触碰反应；反应是明确转折，不强制长影线或巨大反转；随意穿越且不理会该位不算反应；测试不要求在同一独立结构内完成。本软件会话未独立复核原视频，暂以 `review_source=course_coordination`、`verification_status=source_review_reported` 保存来源。本结论只属于意图模式，不能用来取消标准模式的调整结构要求，也不定义尚未核验的量化转折阈值。

标准模式与意图模式分别保存 `mode` 与规则版本。是否允许实体穿越、穿越后的重测要求、第三次测试的调整条件，等课程核验后才能编写判定。先保存观察事实，再表达有效性，不能先用算法评分反推事实或把模型意见写成 GT。

## 意图模式分支：局部课程证据，未启用

来源为 `/Users/stone/Documents/Work/交易体系研究/课程分析/意图模式初步证据.json`，状态 `partial_transcript_and_slides_checked_full_lesson_pending`。下列内容来自研究侧的转写与课件核对；本软件会话只读核对了交接文件，未独立复核原视频。以该文件的规则 ID 追踪，不把局部讲解当作完整入场/止损规则。

| 规则ID | 第14课讲解秒数 | 分支事实 | 证据表示 |
|---|---|---|---|
| INT-STRUCTURE-02 | 1654.55–1680.55 | 测试位置可以跨结构，实际突破或回踩对象须是独立结构 | 分别存 `test_origin_structure_ids` 与 `operating_structure_interval`，未知保留 null |
| INT-BREAK-01 | 1684.55–1698.55 | 有利突破由统一区间和启动K线组成 | `entry_branch=breakout`；分别存 TY 与启动K线边界，不只存穿过平台的点 |
| INT-RETEST-01 | 1698.55–1776.55 | 先突破并有运行幅度，再回到关键位置；以有利突破或短时、有力、小夹角的明确反应入场 | `entry_branch=retest`；存突破、运行、回踩、入场反应四段及各段核验状态 |
| INT-LEAN-01 | 1776.55–1828.55 | 依托只针对POC，突破后运行极有限并贴合POC再有利突破 | `entry_branch=poc_lean`；存 POC 证据、有限运行、贴合与启动边界 |

`has_run_distance`、`has_limited_run`、`short_forceful_reaction` 等定性条件使用 true/false/null 与核验来源，暂不发明 ATR、百分比、角度或根数阈值。未确定的 POC 底部适用范围、止损、仓位和案例截止时点仍是缺项。`mode=intent` 的生产提醒继续保持未实现、需人工复核；这些字段只用于准备证据，不接入现有标准评分。

## POC 取样与数据来源：局部证据约束

同一交接文件新增 `INT-PROFILE-01`（1950.55–1992.55s）、`INT-PROFILE-02`（2100.55–2268.55s）、`INT-VOLUME-SCOPE-01`（2344.55–2442.55s）。研究侧仅局部转写与图表核对，尚未完成原声及完整上下文复核。

- 顺序保留为价格行为识别集中区，再用成交量分布验证。分别存 `price_overlap_interval`、`profile_sampling_interval` 与 `operating_structure_interval`，不得默认三者相同。
- POC 最高柱是价格位置，不等同于分布质量充分。存 `poc_price`、分布观察与 `distribution_quality_status`，不发明最高柱对其他区域的倍数门槛。
- 取样边界存 `start_bar`、`end_bar`、`selection_source`、`verification_status`；缺少精确范围使用 null。协调消息指出 CF 2105.04s、USDCAD 2335.02s 着色范围看起来可能包含横盘前走势，这是待核推断，不能直接当已确认边界，也不能先只用独立结构范围计算POC。
- 成交量来源存 `provider`、`venue`、`volume_kind`（exchange_volume/platform_sample/tick_volume/unknown）、`coverage_scope`、`calculation_method`。课程关于 CFD/单加密交易所量的描述只作为来源核验线索，不自动推断项目中任一供应商实际字段含义。
- 若只有小时 OHLCV，`calculation_method` 必须区分真实逐价成交汇总与按K线量估算的价格分配。当前小时量不能证明已获得完整逐价成交分布；任何未来近似方法须明确标为近似，待数据源与课程取样范围核验后再比较效果。

研究侧补充 `INT-PROFILE-02` 的上下文：2034–2076s 熟练者可直接视觉识别，2812–2862s 期货终端不易调用分布时训练视觉识别。这也是局部课程交接，具体熟练度与数据边界仍待全课核验。不能把成交量分布指标提升为所有意图场景的硬性必备。证据须分别记录 `method=volume_profile`、`method=visual_price_behavior` 或 `method=ohlcv_dwell_proxy`；停留/重合代理不称为已计算的成交量分布POC。视觉方法也不能自动免除独立结构等条件。

以上仅约束将来的证据接口，未实现或启用 POC/意图评分。

## 病例验证矩阵

| 病例 | 当前证据 | 待验证内容 | 当前处理 |
|---|---|---|---|
| AAPL 2026-10-02 15:30 | 已冻结 300 根 OHLC；阻力触点整份编号 222、245、281，旧算法称实体穿越后 2 次恢复 | 实体穿越后所计两次是否有独立反应/调整 | 保持旧分，标记未核验 |
| 连续两根靠近平台 | 可构建最小重现与精确 OHLC | 是否仅一次接触事件 | 不自动算作两个有效事件 |
| 两次接触之间存在调整 | 需要课程确认边界及合格调整示例 | 哪些调整证据足以证明独立 | 待课程条件，不预设 K 线间隔阈值 |
| 第14课 USDCAD 972–998s | 协调课程定位，未提供精确行情截止 | 入场时多元有利条件；避免事后突破偏差 | 不加入盲测正例 |
| INT-14-USDJPY-NO-TRIGGER，第14课2626.55–2664.55s | 2655.03s USDJPY 1h回顾图；转写摘要称结构、集中区与POC已有但有利条件未出现 | 原声“做/不做”极性、触发范围、精确截止；排除右侧后续上涨的结果诱导 | entry_action与six_grades保持null，blind_test_eligible=false；未来回归候选，split_group=COURSE14-USDJPY |
| 600292 2026-02-11 | 现有人工 GT 与图表；历史源未冻结 | GT 的事件边界、SF 与动能的时间关系 | 保留 GT，不能重建后冒充原始输入 |

验收需要分别报告事件定位、独立性判断、六维评分、提醒分类与人工 GT 的差异。接口测试通过不代表以上策略已核验。

## 标准模式动能：不足与尚未出现分别记录

研究侧 `标准模式案例定位.json` 的 `STD-13-AUDUSD-WATCH`，2250–2267s 局部讲解说明：3根合并后仍未明显收至关键区域下方，故课件 DN=C。这是已观察到候选动能但不充分，不能仅因“尚未满足”一律改写为 DN 待定。片仔癀的 DN? 属于另一观察状态。未来证据可分别保存 `trigger_observation_status`（not_observed/observed_insufficient/observed_sufficient/unknown）、候选启动区间、相对关键位的收盘事实及是否收完；评分与这些观察分别保存。

AUDUSD 的 TY=A 来自轻微上斜与大小波动；JX=S 的触点约5及轻微绘线穿越属于该例解释，不推广为通用根数阈值。案例缺精确截止与周期，完整原声未独立复核，继续保持 `blind_test_eligible=false`；本补充不改变生产动能算法、人工GT或已生效策略。

## SF=2nd 正向案例：调整证据与仓位分开

同一研究侧文件的 `STD-13-LUNA`（2291.81–2420.41s）课件为 DL=S、JX=S、LK=S、TY=S、DN=A、SF=2nd。协调侧定位2387–2407s讲解为此前稍有释放，之后有调整且TY在调整内，因此可以做；2410–2412s说明收完介入。这支持将释放后的调整及TY位置作为独立证据，而非只凭SF等级判断。

保留 `entry_action=teacher_says_entry_after_close`、`position_risk=null`，老师明确可介入不代表已说明半风险或全风险。后续下跌等表现不属于入场时证据。精确截止、周期及原声独立核对仍缺失，保持 `blind_test_eligible=false`，仅作为未来SF2正向回归候选，不改变当前生产规则或人工GT。

## DN=B 的经验处理对照：不等于 C 豁免

研究侧 `STD-13-STAINLESS`（第13课2688.53–2756.37s）课件为 DL=S、PT=S、LK=S、TY=S、DN=B、SF=1st。局部转写说明DN收线与力度欠佳；老师认为除DL外三个S优势加一个B瑕疵仍值得关注，并回顾介入。这为B可能经验处理提供对照，不能将“任何B永不可做”宣称为老师完整规则，也不支持必要条件C豁免。

该例无仓位额度说明，精确合约、截止与周期未确认，原声未独立校对；保持 `entry_action=teacher_retrospective_entry_mentioned`、`position_risk=null`、`blind_test_eligible=false`，用于人工复核候选。回顾后的涨势不作为入场判据，单例不构成将生产提醒从DN≥A放宽的依据；现有提醒门槛是当前实现策略，须与课程经验处理范围分别表达。


## 已启用的释放证据保护接口

`ScoreCard.release_phase_evidence` 通过共同分析结果接口持久化，原六维等级不变。对象含 `input_sha256`、`release`、`adjustment`、`ty_at_adjustment_end`、`post_release_structure`、`reset_required`、`reset_episode_id`、`previous_release_data_time`。每段使用整份冻结输入的 `start_bar/end_bar`，并需 `status=verified`、`source_ref` 与 `reviewer`；该状态是有来源的人工/后端复核声明，不代表软件自动识别出了W/M。校验输入哈希、范围、释放先于调整、TY在调整尾部、TY与算法边界相同、启动在TY之后。没有新增释放百分比或调整根数阈值。

SF=2nd缺相应证据时等待人工复核；证据齐全仍等待入场与仓位复核，课程正例没有自动0.5R额度依据。SF=3rd仍不做，并记录新独立结构重置要求。实时品种下一次分析继承未解除的重置要求，不能仅因数值SF变回1st放行；新结构必须完全位于已复核释放之后、与本次DL边界一致且至少90根；存在启动索引时只计启动前的积累。释放复核须携带同一个 `episode_id`，不能以另一事件解除保护。缺证据也禁止实时交易提醒。`previous_release_data_time`是此前SF3观察的行情截止，不冒充已核验释放结束点。重置证据核验通过且新SF=1st后，下一次扫描不再继承该已解决事件的锁定。不同截止时间的GT不继承实时品种锁定；历史v1/v2结果只读保留旧建议。现已提供独立的前台释放事件复核入口；人工六维GT不作为事件复核来源。释放已超出当前冻结窗口时无法凭窗口内数据解除，继续人工待复核，不重建原始证据。

课程 `STD-13-AAPL`（2828–2881s）与LUNA同向支持少量释放后有调整、TY在调整内仍可介入，无仓位额度；与软件AAPL按同标的分组，不额外计算独立样本。第13课NZD/USD三根合并仍为DN S，与SHIB三根合并DN A对照：合并数量与力度、收线分别记录，不能把三根合并直接限定为低于S。以上课程案例原声与精确截止仍待核验，均不进入正式盲测。


### 释放事件人工复核操作（2026-10-05）

详情页“复核释放事件”展示当前冻结图表、300根K线编号和事件ID。复核人按图填写释放、调整、TY尾部或新独立结构的编号，记录复核人、依据来源和说明。状态包括待证、不满足、已人工核验；已核验可撤回。保存不改六维算法等级、不改人工GT，并保留每次操作的冻结OHLC、图表和旧结果。

保存时校验输入指纹、事件ID、最新修订和任务状态；过期页面返回409，非法或语义不成立的区间返回422且不写审计记录。核验只属于该份冻结输入，行情改变需重新复核。重新分析沿用同输入的最新操作，撤回或待证不能恢复较旧的批准。不满足判为不做；SF2形态核验不自动指定0.5R；SF3后的新结构核验也不能跳过动能等其他条件。未出现启动K线的索引-1不计作真实启动。

保存后旧提醒失效，重新分析生成新的扫描结果；已有扫描快照不改写。每次操作的图表独立保存，备份/恢复包括复核审计和图表。此入口记录人工判断及校验时序，不代表软件自动识别W/M或完成策略准确率验证。
