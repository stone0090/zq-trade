# 验收记录

- `venv/bin/python scripts/test.py`：全部应用套件通过，运行器逐套件隔离临时数据路径并禁止外网连接。
- `venv/bin/python -m unittest tests.test_gt_evaluation`：8 项指标、过滤、边界与页面测试；测试集行与成员清单均用替身，SQLite authorizer 拒绝服务中的写操作。
- `openspec validate --all --strict`：4 项通过，0 失败。
- 前端模板 JavaScript 语法检查通过；额外模拟 DOM 执行验证渲染、差异红框、备注 HTML 转义及重置。模拟检查不代表真实浏览器验收。
- `git diff --check` 与新增 Python 文件编译通过。
- 本次列出的 12 个受保护源码及文档文件摘要与开始时一致，保留既存改动。未执行 commit 或 push，未写入封存包。
- 生产数据库摘要在运行期间发生变化，来源未确认；本模块及其测试无生产写入路径，不覆盖或恢复数据库，不能宣称生产库文件摘要不变。

浏览器宿主不可用，本机隔离 HTTP 监听被沙箱拒绝，HTTP 提权请求返回 `approval request failed`。未完成真实浏览器验收。未重启 8000 服务，避免启动迁移及后台任务违反本次数据库边界。

后续入口：本目录 `specs/gt-evaluation/spec.md`、`tasks.md`，页面 `/annotations/evaluation`，API `/api/gt/evaluation`。

## 8000 发布验收

- 2026-12-12 通过 `venv/bin/python scripts/service_ctl.py restart` 发布至本机 `8000`（PID `63685`，`/api/health` 返回 `HTTP 200, status=ok`）。
- 实测回读 `/annotations`（含 `评测对比` 入口）、`/annotations/evaluation` 与 `/api/gt/evaluation`：普通 GT 库 243 条（系统 vs 人工 121/145、系统 vs AI 166/243、AI vs 人工 117/145，准确 121、存疑 39）、测试集 93 条、全量 336 条。
