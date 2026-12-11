# ZQ-Trade 架构设计文档

## 背景

项目有两部分核心能力：

1. **K线分析引擎** - 核心能力，未来面向 Agent 使用
2. **Web 标注系统** - 面向人类，用于后台管理和人工标注

原始项目结构将分析引擎放在 `src/`，Web 系统放在 `server/`，语义不够清晰，且缺少面向 Agent 的统一 API。

## 设计目标

- 分析引擎作为独立包，Agent 一行 `from core import analyze` 即可调用
- Web 系统作为上层应用，单向依赖 core，不可反向依赖
- 命名语义化，目录结构反映架构意图
- 保留 git 历史

## 架构决策

### 1. 目录重命名

| 原路径 | 新路径 | 理由 |
|--------|--------|------|
| `src/` | `core/` | "core" 明确表达核心引擎定位 |
| `server/` | `web/` | "web" 更准确描述 HTTP 服务 + UI 的本质 |
| `src/analyzer/base.py` | `core/types.py` | 符合 Python 惯例，"types" 表明只含数据定义 |
| `src/report/charger.py` | `core/report/chart.py` | 修正命名歧义 |
| 根目录脚本 | `scripts/` | 集中管理 CLI 工具 |
| `doc/` | `docs/` | 符合开源社区惯例 |

### 2. 依赖方向

```
scripts/ ──> core/
web/     ──> core/
core/    ──> (无外部依赖)
```

**严格规则**: `core` 不可以 import `web` 或 `scripts` 中的任何内容。

### 3. Public API 设计 (`core/__init__.py`)

面向 Agent 的一站式接口：

```python
from core import analyze
card = analyze("600802")
```

`analyze()` 封装了完整流程：市场检测 -> 数据获取 -> 六维分析 -> 元数据填充 -> 返回 ScoreCard。

同时导出底层 API 供需要精细控制的场景使用：

```python
from core import fetch_kline, run_full_analysis, AnalyzerConfig, ScoreCard
```

### 4. 序列化层提取 (`core/serializer.py`)

原先 `scorecard_to_dict()`、`extract_grades()`、`_serialize()` 定义在 `web/services/analysis.py` 中。这些是引擎能力而非 Web 专属逻辑，因此提取到 `core/serializer.py`，Web 层直接调用。

### 5. 六维分析流程

```
PT(粗算) -> DL -> PT(修正DL) -> LK -> SF -> TY -> DN
```

每个维度对应 `core/analyzer/` 下的独立模块，由 `scorer.py` 统一编排。

分析结果统一存储在 `ScoreCard` dataclass 中（定义在 `core/types.py`）。

## 新增功能规范

| 场景 | 操作 |
|------|------|
| 新增分析维度 | `core/analyzer/` 新增模块 + `core/types.py` 定义结果类 + `scorer.py` 集成 |
| 新增 Web 页面 | `web/routes/` 新增路由，通过 `from core import ...` 调用引擎 |
| 新增 CLI 工具 | `scripts/` 新增脚本，使用 `from core import analyze` |
| 新增数据类型 | 统一在 `core/types.py` 定义 |
| 新增序列化逻辑 | 统一在 `core/serializer.py` 定义 |

## 应用工程边界

分析任务的提交、排队、取消、结果保存、图表存储、人工标注和 CSV 投影属于应用层。
评级算法仍由现有规则引擎提供；未来看图模型通过同一结果接口接入，不改变这些应用链路。
任务必须记录运行状态；服务重启后中断的任务标记失败，不伪装为完成、不自动重放外部操作。
已取消、已删除或截止日期已修改的记录不得接受旧任务的迟到结果。
SQLite 是人工标注的保存依据，CSV 是可重建投影；投影失败不能回滚已提交标注或向用户误报保存失败。
运行配置和测试数据必须可隔离，默认只监听本机，同一数据库只允许一个应用实例运行调度和后台分析。

## 机会扫描主流程（2026-10）

产品主流程为：启用品种 → 到期扫描 → 行情有效性检查 → 识别器 → 机会记录 → 通知发件箱 → 人工下单。
标注和模拟交易保留为独立辅助工具；自动扫描不创建模拟订单。

- `stocks.monitoring_state`：enabled / paused / archived，与旧 `watch_status` 和模拟持仓独立。
- `scanner.submit_scan`：手动与定时扫描统一提交到 `AnalysisTaskManager`，同品种去重、队列满延后，不丢掉到期记录。
- `market_clock`：按 XSHG/XHKG/XNYS 交易日历检查各自开市、休市、午休和时区；日历不可用显示错误，禁止自动扫描。
- `scan_results`：记录识别器、行情时间、价格、结果；`opportunities` 记录首次发现与最近验证，首次机会保存独立图表快照。
- `notification_outbox`：与机会同事务生成，发送在数据库写事务外执行；失败指数退避，每轮最多五次，允许手动重试。服务重启恢复发送中的记录。
- Webhook 在进程崩溃边界不能保证严格一次投递，重试消息保留同一机会编号。停止品种取消尚未发送的消息，已经发出的网络请求不能撤回。
- 数据刷新失败、时间过旧、时段无效、缺少机会图表都不能产生新提醒。原机会标记为待验证；重新获取有效数据后继续验证。
- 保留原规则阈值，通过 `AnalysisBackend` 输出结构化结果；模型可以提供 `opportunity_key` 区分不同形态，规则默认对连续机会去重。

默认基础扫描间隔为 60 分钟，可设 5–1440 分钟。调度器每分钟挑选到期且开市的启用品种，15 秒检查一次待发送通知。
暂停自动扫描只停止定时提交，手动扫描和已入队任务继续运行；暂停/归档具体品种会取消该品种任务并使机会失效。
手动扫描允许休市时提交，但两小时以上的旧行情不会生成提醒。小时 K 线为当前输入；是否采用未收盘 K 线及识别准确率仍由业务识别器决定。


## 共同判定对象（工程版本 legacy-policies-v1）

core/decision.py集中现有分析仓位策略与提醒候选/确认条件，保留两个显式策略分支，未改变任何评级阈值。分析策略可能给0.5R，而提醒策略仍要求SF=1st；页面展示差异，不把分析建议自动转为提醒。该历史策略待课程核验，不宣称老师规则已确认。

AnalysisResult生成decision，包含strategy_version、verification_status、mode、grades、analysis、alert和evidence；新结果与冻结发现快照保存同一对象。旧记录只在读取时适配，不写回GT。意图模式只预留mode，不沿用标准模式自动放行。

规则引擎冻结本次小时OHLCV及哈希到score_card.input_evidence；详情依据来自这份原始输入，GET /api/stocks/{id}/evidence校验哈希后返回。历史结果没有输入时明确标明缺失，不用后续行情补造过去证据。

平台测试事件表示保留legacy_points并标independent_events_not_verified。后续可增加测试事件起止、接近方向、触碰后的反应、两事件间调整区间、跨结构关联和出处；距离/调整有效性阈值等待教学证据，当前计数不变。

### 标准必要条件否决版本 standard-required-conditions-v2

证据 `ZSQ-TY-20260502`（周会正文2.1）明确标准模式必要条件完全不满足时不得用其他优势弥补。新仓位判定在旧半风险分支前检查 DL/PT/LK/TY/DN 的明确 C，返回“不做”；缺项/未知/待定不得给出开仓建议。SF 使用原有数值类别，不映射为 C，该段记录 v2 历史行为；后续 v3 已取消 SF2nd 自动半风险，新结果使用下述 v4。六维等级算法和交易提醒阈值不变。

`legacy_analysis_position` 保留作历史重放，新 `standard_analysis_position` 负责 C 否决。ScoreCard 新增 analysis_strategy_version，结果契约同步核验算法等级与开仓建议；详情按保存的版本展示。旧记录没有版本字段时仍解释为旧分析策略，不重写既有分析和 GT。共同接口版本为 decision-contract-v2，提醒分支保持 legacy-alert-v1。

新结果入口 `decision_for_result` 默认执行当前标准 C 否决，规则/模型后端均不能通过漏传或伪造旧版本绕过；`AnalysisResult` 还会同步 position_size 与 score_card。只有详情读取旧记录的明确 `historical=True` 路径保留旧策略回放。标注表单的差异提示和“填入算法评级”读取 decision 的算法等级及算法建议，不读取人工优先的详情字段。

### 当前资格 standard-source-qualified-v4

v4 保留各维评级与历史重放，取消新结果中以 TY/DN 优势弥补其他缺陷的自动 0.5R 建议，改为等待人工核验。所有后端的新 1R 建议也必须满足现有完整等级筛选，否则等待；不据此将 B 等级普遍认定为失败。第30课已收线两笔分批风险需全部交易条件齐备，当前未自动实现；ASR 来源尚未完成原音频核验。风险金额按用户市场配置、币种、单位及成交成本单独核算，算法等级不保证风险上限。历史读取保留原版本和原建议，GT 不写回。
