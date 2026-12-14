## Why

docs/NEXT.md 第 1 项。TVTX、TDAY 在冻结输入、入口及六维都未变化时，完整对比仍报 409。复核依赖缺失的 PT 坐标，无法分辨缺证和真实冲突。

## What Changes

- 复核和绘图共享当前版本、冻结小时线、评估点和预测绑定的正式价带。
- 缺证时明确提示补证，保留版本和等级冲突检查。人工分歧保留为存疑。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `gt-review-entry` 人工复核的 PT 证据核验与冲突提示。

## Impact

普通 GT 复核、图表坐标及 labels 接口。保持封存引擎、人工历史、AI 标签和正式评级不变。并行分支暂缓发布。
