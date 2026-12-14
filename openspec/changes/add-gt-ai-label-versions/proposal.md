## Why

M1-C 要把新规则下的 AI 参考和来源未知的旧标注分开。原 labels 无法证明新旧参考与同一小时入口绑定。

## What Changes

- 显式连接上的增量建表、只追加写入、分版读取和脱敏的训练盲标输入。
- 提供 B 的接线约定、合成验收与十例试点方案，暂缓真实标注及发布。

## Capabilities

### New Capabilities

- `gt-ai-label-versions`：独立保存 AI 版本并隔离评估入口后的信息。

### Modified Capabilities

无。

## Impact

仅新增服务、隔离测试和本变更说明。主库初始化、评分、路由、人工原评及裁决、测试集和历史 labels 保持原状。
