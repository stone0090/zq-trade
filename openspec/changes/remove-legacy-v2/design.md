# Design

## Context

旧工作台独占路由、静态文件、固定坐标测量和试标流程。原有 GT 三方看板直接使用历史标注和人工复核。

## Goals / Non-Goals

移除实验运行路径，保持 /v1 与首页共用处理函数。保留原复核修复、扫描退避、备份与调度，不触碰另一仓库和历史库表。

## Decisions

移除注册、模板条件分支及专用模块，避免隐藏入口后 API 仍可调用。保留负向访问测试。旧提案作为历史存档，不合并已撤销的能力。发布前后只读比较数据库摘要。

## Risks / Trade-offs

旧书签和试标命令失效。需要重现时取 zq-v1-final-20261215 的隔离副本，勿回滚或覆盖运行库。

## 退役记录

2026-12-15 将以下旧实验文档原样移入 openspec/changes/archive/ 下同日目录。各项任务均已完成，旧增量规范随实验撤销，均不进入主规范。原 prepare-gt-blind-pilot 没有单独的 design.md，设计细节见该目录的 handoff.md、runner.md 和 provenance.md。文中命令对应清理前的标签。

- 页面与取证　add-gt-version-workbench、add-gt-structure-preview、add-v2-structure-evidence
- 试标　add-gt-ai-control、add-gt-ai-label-versions、prepare-gt-blind-pilot、fix-gt-ai-dl-grades
