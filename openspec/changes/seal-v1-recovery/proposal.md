## Why

源码标签不包含运行中的 SQLite 和四批独立回执。既有重封备份早于当前正式版本，需要可独立核对的恢复证据。

## What Changes

- 增加本地封存及隔离恢复命令，核对 243 条库内样本、93 条留出样本和历史参考。
- 增加独立测试和实测记录，不重新判级、不切换线上服务。

## Capabilities

### New Capabilities

- `v1-recovery` 约束冻结材料、校验范围和隔离恢复。

### Modified Capabilities

无。

## Impact

仅增加 scripts、独立测试、变更说明及本机受控备份。沿用现行冻结输入、入口和回执校验逻辑。
