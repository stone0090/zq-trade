## Why

现有关注分档无法单独评估两周内可长满 90 根的结构及等待第三轮测试的成熟平台。先衡量冻结评级卡能否支持这两类判断。

## What Changes

- 增加显式调用的 attention-v5 纯函数，保留 v4 标准分档。
- 用七条冻结系统评级生成只读对照，列明证据缺口。

## Impact

涉及 opportunity-attention、gt-rating-evidence 和离线测试入口。生产扫描、提醒、交易及六维评级均保持原状。
