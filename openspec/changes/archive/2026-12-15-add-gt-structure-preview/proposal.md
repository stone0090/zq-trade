# Proposal

## Why

M2-D 第二轮需要在 B 工作台独立核验旧入口的父窗、历史截止和试价证据，防止混淆旧坐标、新测量和自动评级。

## What Changes

新增只读服务、独立局部模板和合成测试。缺证列项，不启动回放或写缓存。

## Capabilities

### New Capabilities

- `gt-structure-preview` 固定入口的结构诊断预览。

### Modified Capabilities

无。

## Impact

只调用已合入的 B 校验和 D 内核，页面与路由由集成分支接线。既有 V1、V2 结果和比较均不变。
