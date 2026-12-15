## Why
M1-B 需要让使用者核查同一 GT 样本的冻结输入、版本和首次分歧，避免把旧评级误认为新版结果。

## What Changes
保留原稳定入口，新增 /v1、/v2 与 /compare。首版覆盖主库 GT，提供显式 V1 对 V1 展示自检以及独立的标注与引擎适配入口。

## Capabilities
### New Capabilities
- `gt-version-workbench` 覆盖只读版本预览与冻结小时线对照。

### Modified Capabilities
无。

## Impact
仅涉及 Web、合成测试及验收说明。无数据库迁移、生产写入、新调度或评级规则变更。关注事件、实际引擎和 AI 标注接线留待集成。

## 第二轮 M1-B2
合入 C 首版后接通主库 AI 版本选择、历史 AI 独立展示与单例 GET 回读。写入和注册由 C 的独立控制端承担，禁止工作台迁移或追加。
