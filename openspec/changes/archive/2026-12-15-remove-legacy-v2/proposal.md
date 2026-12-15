# Proposal

## Why

GT-18。封板版本仍把依赖旧坐标的实验展示为新版。独立项目已启动，需从稳定版移除整条实验路径。

## What Changes

- **BREAKING** 移除预览和对照页面、比较 API、静态资源、固定坐标模块和仅供旧实验的试标工具。
- 保留首页与 /v1 书签、原三方复核、版本回退能力和历史数据。

## Capabilities

### New Capabilities

- `stable-navigation` 约束稳定站点的入口和独立运行。

### Modified Capabilities

无。

## Impact

影响旧书签及实验脚本调用者。无需迁移数据库，不修改独立项目。
