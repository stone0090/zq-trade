# GT-18 · V1 清理验收

2026-12-15，运行代码 b80024c6。原封板标签保持不变。清理仅限 zq-trade。独立项目 zq-trade-v2 的 README.md、DESIGN.md、VERIFY.md 仍由其独立仓库管理。

- 删除 25 个实验文件。与初始封板基线相比，首页模板完全相同，应用路由文件仅多 /v1 同页别名。保留原有 GT 三方评测、复核、恢复与退避逻辑。运行目录无实验代码引用。
- venv/bin/python scripts/test.py 通过 31 组离线测试，包括 3 项新入口回归。openspec validate --all --strict 发布前通过 12 项。
- 本机 8000 用 scripts/service_ctl.py 重启，健康检查和数据库均为 ok，调度运行，工作线程存活。清理前后均有 1 项历史分析失败，本次未重算。
- 线上 /、/v1、/annotations、/annotations/evaluation、/scan、/opportunities、/settings 均为 200，有服务状态栏且无版本切换。首页与别名内容一致。原 GT 看板仍显示 ac2ef26f108e。
- /v2、/compare、/api/gt/compare/ai、旧工作台 JS、CSS 均为 404，另验带查询参数的预览、自检和试标访问。
- 只读事务中逐表对所有行的完整字段元组表示取 SHA-256，按行摘要排序后再次取 SHA-256。发布前后计数与内容摘要全部一致。labels 243 行，label_revision_history 1050 行，gt_annotation_reviews 334 行，gt_current_ratings 跨版本 3690 行，gt_ai_versions 2 行，gt_ai_attempts 22 行。
