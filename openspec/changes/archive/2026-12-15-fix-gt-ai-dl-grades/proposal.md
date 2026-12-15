## Why
M1-C3。分版服务把 DL 与 PT、LK 等维度共用等级集合，允许了交易规则第 83、90、91、135 行不支持的 DL=A/B。已有记录需要保留审计身份，并从可用参考中排除。

## What Changes
- 统一控制端预检、追加与精确回读的 DL 资格检查。
- 保留原始结果与来源，回读明确缺证原因。新登记使用 gt-blind-p2。

## Capabilities
### Modified Capabilities
- `gt-ai-label-versions`：限定 DL 取值、止步与存量不合规结果的读取语义。

## Impact
仅 C 服务、控制命令和合成回归。无数据迁移，不修改旧版本、G 的规则和提示、B 页面或主库。
