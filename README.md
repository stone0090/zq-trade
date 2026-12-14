# ZQ-Trade

> **V1 已于 2026-12-15 封板。** [封板与恢复记录](docs/V1_FINAL.md) · [本机 V1](http://127.0.0.1:8000/v1)。本仓库中的 `/v2`、`/compare` 和相关代码仅保留旧实验。新产品在独立仓库 `zq-trade-v2` 设计。

基于小时 K 线的六维量化交易条件分析与标注管理系统（支持 A 股 / 港股 / 美股），围绕 **DL / PT / LK / SF / TY / DN** 六个维度进行规则分析、GT 样本库复核、多维度对比与机会扫描监控。

## 六维分析体系

| 维度 | 名称 | 说明 | 评分口径 |
| :--- | :--- | :--- | :--- |
| **DL** | 独立结构 | 识别横盘调整区间与有效结构 | `S / C` |
| **PT** | 平台位 | 识别阻力位与支撑位区间、触碰及穿越恢复 | `S / A / B / C` |
| **LK** | 轮廓质量 | 评估对称性、密集度、尾部破位与单边特征 | `S / A / B / C` |
| **SF** | 释放级别 | 评估尾部动能释放与回踩需求 | `1st / 2nd / 3rd` |
| **TY** | 挤压收敛 | 检测调整末端 K 线实体/振幅收敛特征 | `S / A / B / C / 待定` |
| **DN** | 动能突破 | 识别突破触发信号、力度比与放量比 | `S / A / B / C / 待定` |

## 项目结构

```text
zq-trade/
├── core/                  # 核心分析引擎（独立于 web/）
│   ├── analyzer/          # 六维评分引擎
│   ├── data/              # 行情获取与本地缓存（仅小时 K 线）
│   ├── intent/            # 意图与结构化评估
│   ├── report/            # 报告输出与 K 线图表渲染
│   ├── types.py           # 核心数据结构
│   └── serializer.py      # 评分卡序列化
├── web/                   # FastAPI + Jinja2 + SQLite Web 系统
│   ├── app.py             # 应用入口与生命周期管理
│   ├── config.py          # 环境变量与路径配置
│   ├── database.py        # SQLite 连接与表结构迁移
│   ├── routes/            # HTTP / API 路由（品种库、GT 标注、扫描、提醒、设置）
│   ├── services/          # 业务服务层（GT 评级、扫描调度、图表、导出、通知）
│   ├── templates/         # Jinja2 页面模板
│   └── static/            # 前端静态资源
├── scheduler/             # 定时扫描与监控调度引擎
├── scripts/               # 服务启动、隔离测试、备份恢复及 GT 工具脚本
├── tests/                 # 自动化测试集（含 18 套离线隔离应用测试）
├── openspec/              # 规范、问题清单 (BACKLOG.md) 与研发流程 (WORKFLOW.md)
├── docs/                  # 交易规则、契约文档与重构路线图 (REFACTORING_PLAN.md)
└── start.sh               # 本地服务启动脚本
```

**依赖规则**：`web/` 与 `scripts/` 可调用 `core/`，`core/` 不得 import `web/`。

## 快速开始

### 1. 环境准备

```bash
python3 -m venv venv
venv/bin/python -m pip install -r requirements.lock.txt
```

### 2. 启动 Web 服务（默认 `127.0.0.1:8000`）

```bash
bash start.sh
# 或
venv/bin/python scripts/serve.py
```

### 3. 运行测试与规范校验

```bash
# 运行 20 套离线隔离应用测试（不触碰生产数据与外部网络）
venv/bin/python scripts/test.py

# 扩展离线回归：合成输入、临时数据目录，完整入口限时 60 秒
venv/bin/python scripts/test_extended.py

# 校验 OpenSpec 规范
openspec validate --all --strict

# 检查线上健康状态
curl -fsS http://127.0.0.1:8000/api/health
```

测试分类、逐文件实测结果和历史脚本处置见 [测试与脚本盘点](docs/TEST_AND_SCRIPT_INVENTORY.md)。

### 4. 数据备份与恢复

```bash
venv/bin/python scripts/backup.py create
venv/bin/python scripts/backup.py verify data/backups/<备份目录>
venv/bin/python scripts/backup.py restore data/backups/<备份目录> --target-data-dir /absolute/path/to/restored-data
```

## 运行与数据说明

- **配置方式**：通过环境变量配置（参考 `.env.example`）；`ZQ_DATA_DIR` 可隔离数据库、CSV 投影、图表与日志目录。
- **单实例保护**：同一数据库（`data/zqtrade.db`）通过 `.runtime.lock` 禁止多实例并发写入，请勿使用多 Uvicorn worker。
- **数据持久化**：SQLite 为主存储，`data/labeled_cases.csv` 为异步派生投影；日志默认轮转写入 `logs/application.log`。
- **更多文档**：协作规则见 [AGENTS.md](AGENTS.md)，交易口径见 [docs/TRADING_RULES.md](docs/TRADING_RULES.md)，工程重构规划见 [docs/REFACTORING_PLAN.md](docs/REFACTORING_PLAN.md)。
