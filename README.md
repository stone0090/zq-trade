# ZQ-Trade

基于小时K线的六维量化开仓条件分析引擎。通过 DL/PT/LK/SF/TY/DN 六个维度对股票进行系统化评估，判断是否满足开仓条件并给出仓位建议。支持 A股/港股/美股。

## Quick Start

```python
from core import analyze

card = analyze("600802")                          # A股
card = analyze("HIMS", end_date="2026-03-07")     # 美股 + 指定日期
card = analyze("02610", bars=400)                 # 港股 + 指定K线数
```

返回的 `ScoreCard` 包含六维分析结果、综合结论和仓位建议。

当前完整六维分析仅实现做多。`analyze(..., direction="long")` 为默认方向；
`short`、`None`、`auto` 等方向会在取行情前被拒绝，市场为美股也不会自动启用空头流程。
新评分卡用 `analysis_direction` 记录分析方向，旧卡保留未知状态。
单项动能检测能够识别下破，并不表示空头的六维、入口和提醒条件已实现。
老师案例仍须分别核准原始方向、历史截止、周期和入口分支；未知方向不能由图形涨跌替代。
旧 `batch_compare.py` / `batch_charts.py` 的 CSV 批量入口已停用，防止按周会快照重新取数比较 GT 或覆盖历史图。
旧 `tests/test_regression.py` 的 CSV 正确率入口同样停用。
GT 重放使用现有来源资格和冻结输入路径；历史显示图使用 `scripts/repair_analysis_charts.py` 从已存输入与评分卡恢复。
`replay_gt_calibration.py` 的开仓清单须明确 `direction="long"`、`entry_mode="standard"` 和小时周期。
清单自填 `closed_bar_target` 不能授予比较资格：`gt_context_binding` 还须包含当前
`stock_id`、老师 `case_id`、`review_sha256`、`label_sha256` 和 `input_sha256`，
并通过原判断、实际行情、截止与入口资格的一致性校验。
通过绑定的校准结果也只作诊断，不作为正式老师正确率；旧清单及既有输出保留原样。
含条件句的原判断不按关键词转成正反例。已有来源复核明确绑定了同一所评收线和
实际否决场景时，可读取其中的结构化 `no_entry`，同时保留尚未发生的条件许可与原判断全文。
绑定老师案例或声明老师同输入比较的清单先核来源，再进入评分器。未通过时只保存受阻原因，
不生成做多评分或系统图；评分期间来源变化也不能发布混合结果。独立探索诊断须明确区分。

## 项目架构

项目由两部分组成：

| 模块 | 定位 | 说明 |
|------|------|------|
| `core/` | K线分析引擎 | 核心能力，面向 Agent 设计，一行 import 即可调用 |
| `web/` | 标注管理系统 | 面向人类，提供批量分析、人工标注、对比验证的 Web 界面 |

**依赖规则**: `web` 可以 import `core`，`core` 不可以 import `web`。

```
zq-trade/
├── core/                       # 核心分析引擎 (Agent API)
│   ├── __init__.py             # Public API 入口 (analyze, fetch_kline, ...)
│   ├── types.py                # 数据结构定义 (ScoreCard/GradeScore/AnalyzerConfig)
│   ├── serializer.py           # ScoreCard 序列化工具
│   ├── analyzer/               # 六维分析器
│   │   ├── scorer.py           # 综合评分引擎 (run_full_analysis)
│   │   ├── structure.py        # DL 独立结构检测
│   │   ├── platform.py         # PT 平台位检测
│   │   ├── contour.py          # LK 轮廓质量评分
│   │   ├── squeeze.py          # TY 挤压收敛检测
│   │   ├── momentum.py         # DN 动能突破检测
│   │   └── release.py          # SF 释放级别评估
│   ├── data/
│   │   └── fetcher.py          # 数据获取 (Sina/akshare/yfinance，本地缓存)
│   ├── report/
│   │   ├── printer.py          # 终端格式化报告
│   │   └── chart.py            # K线分析图表生成 (matplotlib)
│   └── utils/
│       └── helpers.py          # 通用工具函数
├── web/                        # 标注管理系统 (Web UI)
│   ├── app.py                  # FastAPI 应用
│   ├── config.py               # 配置
│   ├── database.py             # SQLite 数据库
│   ├── models.py               # 数据模型
│   ├── routes/                 # 路由
│   │   ├── tags.py             # 标签管理
│   │   ├── stocks.py           # 股票管理 (导入/分析/筛选)
│   │   └── labels.py           # 人工标注 + 导出
│   ├── services/
│   │   ├── analysis.py         # 分析服务 (调用 core 引擎)
│   │   └── export.py           # 数据导出
│   ├── templates/              # Jinja2 模板
│   └── static/                 # 静态资源
├── scripts/                    # CLI 工具脚本
│   ├── analyze.py              # 单股分析 CLI
│   ├── serve.py                # 启动 Web 服务
│   ├── batch_analyze.py        # 批量分析 + 图表
│   ├── batch_charts.py         # 批量生成图表
│   └── batch_compare.py        # 算法 vs 人工标注对比
├── docs/                       # 设计文档
│   ├── TRADING_RULES.md        # 版本化工程规则与来源边界
│   └── architecture.md         # 项目架构设计
├── tests/                      # 测试
│   ├── regression_test.py      # 回归测试（算法 vs 人工标注）
│   ├── test_api.py             # API 测试
│   └── ...
├── data/                       # 数据目录
│   └── labeled_cases.csv       # 人工标注案例集
├── requirements.txt
└── environment.yml
```

## 六维分析体系

| 维度 | 名称 | 说明 | 评分 |
|------|------|------|------|
| **DL** | 独立结构 | 识别盘整区间，检测价格是否形成有效的横盘调整结构 | S/C |
| **PT** | 平台位 | 检测阻力位和支撑位区间，评估触碰次数、间隔分布和穿越情况 | S/A/B/C |
| **LK** | 轮廓质量 | 评估调整形态的视觉质量：对称性、密集度、尾部破位、波峰均匀性、单边趋势检测 | S/A/B/C |
| **SF** | 释放级别 | 评估尾部是否向突破方向蹭动消耗动能，含退化规则和PT距离检测 | 1st/2nd/3rd |
| **TY** | 挤压收敛 | 检测调整末尾K线实体是否收敛挤压（基于ATR，严格模式用body度量） | S/A/B/C/待定 |
| **DN** | 动能突破 | 检测是否出现突破触发信号，评估力度比和放量比 | S/A/B/C/待定 |

## Agent API

面向 Agent 设计的一站式接口：

```python
from core import analyze, scorecard_to_dict, extract_grades

# 一站式分析
card = analyze("600802")

# 获取结论
print(card.conclusion_lines)       # 综合结论
print(card.action_recommendation)  # 操作建议
print(card.position_size)          # 仓位建议

# 序列化为 dict/JSON
data = scorecard_to_dict(card)     # -> dict (可直接 json.dumps)
grades = extract_grades(data)      # -> {'dl_grade': 'S', 'pt_grade': 'A', ...}
```

底层 API（需要更细粒度控制时使用）：

```python
from core import fetch_kline, run_full_analysis, AnalyzerConfig, ScoreCard

df = fetch_kline("600802", bars=300)
config = AnalyzerConfig()
card = run_full_analysis(df, symbol="600802", config=config, market="cn")
```

## CLI 使用

```bash
# 单股分析
python scripts/analyze.py analyze 600802
python scripts/analyze.py analyze 605277 --end 2026-01-15 --chart
python scripts/analyze.py analyze 603978 --bars 600

# 批量分析 + 图表
python scripts/batch_analyze.py

# 批量生成标注案例图表
python scripts/batch_charts.py

# 算法 vs 人工标注对比
python scripts/batch_compare.py

# 回归测试
python tests/regression_test.py
```

## Web 标注系统

```bash
# macOS / Linux：首次安装（推荐 Python 3.12）
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt

# 启动服务
bash start.sh
# 或：venv/bin/python scripts/serve.py

# 访问 http://localhost:8000
```

服务默认只监听本机 `127.0.0.1:8000`，首次启动会从
`data/labeled_cases.csv` 导入历史标注，数据库保存在 `data/zqtrade.db`。
若端口已被占用，请先检查已有服务；启动脚本不会终止其他进程。

当前还包含品种池、状态流转、定时监控、新闻采集和模拟交易页面。
评分由 `core/` 中的六维规则算法完成，目前没有大模型服务调用。
首次导入只有 CSV 中的评分与备注，K线图需要获取行情后重新分析生成。

功能：
- **股票导入**: 输入股票代码列表，可选指定截止日期和标签，支持自动触发分析
- **标签分组**: 多对多标签系统，股票可同时属于多个标签，支持按标签筛选和批量分析
- **六维评分**: 自动运行 DL/PT/LK/SF/TY/DN 六维分析，生成K线图表
- **人工标注**: 逐只标注六维评分 + 结论判断，支持快捷键操作（Ctrl+S/方向键/Ctrl+Enter）
- **数据导出**: 导出全部或按标签导出 CSV，标签修改实时同步到 `labeled_cases.csv`
- **单只重分析**: 修改截止日期后可对单只股票触发重新分析
- **标注一致性复测（2026-10-03）**：当前 CSV 有 14 条案例，80 个已标注维度中 69 个与算法一致（86.2%）。这是算法与人工 GT 的一致性，不是交易收益指标；603978 的 PT 相比保存的算法基线由 S 变为 A，仍需核对数据与规则。
- **功能回归**：`venv/bin/python tests/test_workflow_fixes.py -v`，使用临时数据库验证行情时间、快照、取消、风控、订单、止损和调度持久化。

## 安装

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

pip install -r requirements.txt
```

> TA-Lib 需要预先安装 C 库，Windows 可从 [talib-build](https://github.com/cgohlke/talib-build/releases) 下载预编译 whl。

## 数据源

| 市场 | 数据源 | 缓存目录 |
|------|--------|----------|
| A股 | Sina Finance (主) + akshare (备) | `data/cn/` |
| 港股 | akshare | `data/hk/` |
| 美股 | yfinance | `data/us/` |

## 开发规范

1. **新增分析维度**: 在 `core/analyzer/` 下新增模块，在 `core/types.py` 中定义结果数据类，在 `scorer.py` 中集成
2. **新增 Web 功能**: 在 `web/routes/` 下新增路由，通过 `core` 的 Public API 调用分析引擎
3. **新增脚本工具**: 在 `scripts/` 下新增，使用 `from core import analyze` 调用引擎
4. **依赖方向**: `core` 保持独立，不依赖 `web`；`web` 和 `scripts` 通过 `core` 的 Public API 调用
5. **数据类型**: 所有分析相关的 dataclass / enum 定义在 `core/types.py`
6. **序列化**: ScoreCard 序列化统一使用 `core/serializer.py`

### 应用工程检查

应用层提供持久化分析队列、取消与重启恢复、提交后的 CSV 投影、健康检查和一致性备份。
规则引擎保持现有评级逻辑；可通过 `web/services/analysis_contract.py` 的 `AnalysisBackend` 与 `AnalysisResult` 接入其他分析器。
结果必须包含六维评级、数据时间、有效价格和结构化结果，图表存入配置的图表目录。HTTP 路由不直接依赖评分实现。

```bash
# 与当前验证环境一致的依赖（Python 3.12）；升级后重新验证并更新锁文件
venv/bin/python -m pip install -r requirements.lock.txt

# 八组应用测试：临时数据目录、独立进程、禁止外部网络
venv/bin/python scripts/test.py

# 运行状态、队列状态和 CSV 同步状态
curl http://127.0.0.1:8000/api/health

# SQLite 一致性备份，包含数据库、从数据库生成的 CSV、关联图表和 SHA-256 清单
venv/bin/python scripts/backup.py create
venv/bin/python scripts/backup.py verify data/backups/<备份目录>

# 恢复只允许新目录或空目录，不覆盖现有数据
venv/bin/python scripts/backup.py restore data/backups/<备份目录> --target-data-dir /absolute/path/to/restored-data
ZQ_DATA_DIR=/absolute/path/to/restored-data bash start.sh
```

配置使用环境变量，参考 `.env.example`；服务不会自动加载此示例文件。
`ZQ_DATA_DIR` 可隔离数据库、CSV、图表与日志；也可分别设置对应路径。
默认只监听 `127.0.0.1:8000`，使用 `ZQ_PORT` 修改端口。
同一数据库只允许运行一个应用实例，不使用多个 Uvicorn worker；不同实例必须设置独立数据目录。
测试或仅标注使用 `ZQ_SCHEDULER_ENABLED=0` 关闭定时任务，`ZQ_IMPORT_LABELED_CASES=0` 关闭首次 CSV 导入。

分析在后台单工作线程排队，默认最多 32 个活动任务。接口返回任务 ID，仪表盘显示任务历史；重复提交同一股票返回 409，队列满返回 429。
取消会立即阻止结果保存，但已经发出的行情请求须等待数据源自身超时或返回；不会强制杀死 Python 线程。
服务重启后未完成任务显示为“重启中断”，需用户重新提交，避免重复执行外部请求。
修改截止日期或删除记录后，旧分析结果无法覆盖新记录。每次生成独立图表文件，人工快照也使用独立副本。

SQLite 是标注的保存依据，CSV 是派生文件。数据库提交成功而 CSV 写入失败时，保存仍成功，页面提示同步待重试；服务每 30 秒重试，也可手动点击“重试 CSV 同步”。
导入标记独立于标签保存，删除“历史导入”标签不会在重启时重新导入已删除记录。
应用日志位于 `logs/application.log`（自定义数据目录时为其 `logs` 子目录），自动轮转；接口错误返回请求编号，避免把内部堆栈直接显示给用户。
前端脚本语法和转义检查需要 Node.js（未安装时跳过此项）。GitHub Actions 运行相同的隔离测试，实际行情源与外部通知验收另行执行，不用联网结果替代工程回归。

### 机会扫描模式

首页为交易提醒，主要入口为品种库、扫描运行和设置，标注页面移至 `/annotations`。
品种库支持批量导入、标签、搜索、分页以及启用/暂停/归档；归档后可重新启用，历史机会仍保留。
扫描运行页配置基础扫描间隔、暂停自动扫描或立即扫描；实际调度按市场交易日历执行。
机会详情保存发现时的图表和识别依据，支持标记已查看、忽略、恢复未查看以及失败通知重试。
模拟交易与高级调度移入辅助工具，交易机会提醒不会受到模拟账户资金或持仓数限制。

开发验收使用 `venv/bin/python scripts/test.py`，共八组隔离、离线测试，包括扫描/机会/通知链路与前端语法检查。
浏览器的受控机会测试用于验证产品流程，真实数据源和识别质量需分别验证；不把受控识别结果当作实际交易信号。

配置中心 `/settings` 集中管理扫描间隔、自动扫描开关、通知渠道、提醒详情地址及投递参数。设置持久化到 SQLite，每次扫描/投递读取当前值，无需重启。修改扫描间隔会按最近成功时间重排正常启用品种的下次扫描时间；失败品种保留恢复重试时间。后台每分钟检查到期品种，提醒每15秒处理一次，均为内部调度频率。暂停自动扫描不撤销执行中的任务，手动扫描仍可执行。

投递参数：每轮最多发送次数默认5（1–20），重试基准秒数默认30（5–600，首次失败等待2倍，指数退避上限一小时），每轮处理数量默认10（1–100）。保存后用于后续投递，已排定的重试等待时间不变，已发送记录不重发。端口、数据目录等启动环境参数仍需重启；行情新鲜度与识别规则未开放调整。

导航仅保留交易提醒、品种库、扫描运行、配置中心和标注；辅助工具菜单已隐藏，原模拟交易、调度与统计路由和数据仍保留供维护使用。扫描运行只展示已提交、有异常或手动触发的记录，后台空检查不占用列表。失败品种入口自动勾选扫描失败筛选；批量扫描仅提交所选启用品种。

品种库是首页和第一导航入口，标注紧随其后：品种库、标注、扫描运行、交易提醒、配置中心。`/opportunities` 为提醒列表。同一股票以截止时间区分样本，列表默认截止时间倒序。日期型截止值表示当天收盘；支持 `YYYY-MM-DD HH:MM[:SS]` 的交易所当地时间，精确截止值不会包含后续K线。

提醒详情中的“加入标注”使用首次发现时的独立图表快照和行情时间，不使用最新扫描替换当时证据。同一股票、市场和截止时间复用已有样本，不覆盖已存在的图表、人工GT或说明。新样本先为未标注，人工保存后才成为GT；不同截止时间各保留一份。

休市手动扫描按交易日历使用最近交易时段的有效 K 线，保留分析、图表及机会快照，可继续用于 GT 标注；交易提醒等待开市后的实时扫描确认。过早交易日、缺少最近时段或超前的行情仍拒绝发布。
