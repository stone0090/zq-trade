## 1. Implementation
- [x] 1.1 新增只读三方聚合服务与 API。
- [x] 1.2 新增仪表盘与 GT 库入口，保留独立标注来源。
- [x] 1.3 添加隔离离线指标、过滤、边界与页面测试并接入测试入口。
- [x] 1.4 完成应用测试、严格规范校验、模板语法及脚本运行检查，核实受保护源码不变。
- [x] 1.5 已通过 scripts/service_ctl.py restart 发布至本机 8000（PID 63685），完成 /annotations、/annotations/evaluation 与 /api/gt/evaluation 实测回读（GT 库 243 条、测试集 93 条、全量 336 条，系统 vs 人工 121/145、系统 vs AI 166/243、AI vs 人工 117/145）。
