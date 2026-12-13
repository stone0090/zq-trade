## Why

TGLS K337 做多时，PT 短窗借助长包络满足长度条件；其新增区间没有原带触价，现有宽松轮次上限仍使 PT=A 通过。

## What Changes

- 增加长包络同结构归属、独立退离与返回、轮次时间分布三项资格检查。
- 让原带和备选各自取得可复算证据，记录首次失效原因及后续评级。

## Capabilities

### Modified Capabilities

- `gt-rating-evidence` 增加 PT 长包络资格和独立轮次证据。

## Impact

范围限定于 `short_platform.py:22–69` 的长包络资格及其冻结回放，沿用现有穿越恢复规则。可独立于 300140 变更实施与验收。
