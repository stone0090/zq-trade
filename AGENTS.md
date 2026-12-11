# ZQ-Trade 研发协作规范

## 流程与边界
- 任务入口：[问题清单](openspec/BACKLOG.md)、[研发流程](openspec/WORKFLOW.md)、[交易规则](docs/TRADING_RULES.md)、[重构路线图](docs/REFACTORING_PLAN.md)。
- 涉及用户可见行为或六维判定的改动，关联 `openspec/changes/` 变更及可复算验收场景；修改前先确认既有规则与当前线上版本。
- 禁止在仓库外新增 `runpy` 热补丁或私有评测目录；所有代码改动与配置变更均须纳入 Git 管理，严禁提交数据库、日志、运行态缓存或密钥。

## 工程铁律
- **依赖方向**：`web/` 与 `scripts/` 可调用 `core/`，`core/` 不得 import `web/`。
- **数据铁律**：A 股 / 港股 / 美股统一使用小时 K 线，严禁以日 K 线替代或兜底。
- **环境约定**：统一使用 `venv/bin/python` 执行脚本、服务与测试，不混用系统 Python。

## GT 评测与 8000 发布验收
- GT 分析使用同一冻结行情与评估入口；AI、人工与系统评级独立记录，争议保留原值与冻结证据。
- 凡作为 GT 使用的样本及评级参考须录入 GT 库，并通过本机 `8000` 服务回读样本详情、冻结行情与系统评级后再汇报。
- 改动通过测试（`venv/bin/python scripts/test.py`）与规范检查（`openspec validate --all --strict`）后，默认发布到本机 `8000` 并核对 `/api/health` 与页面回读；当次要求暂缓上线时除外。
