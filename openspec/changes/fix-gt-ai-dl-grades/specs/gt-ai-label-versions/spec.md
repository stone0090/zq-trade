## ADDED Requirements

### Requirement: DL 的准入和历史隔离
服务 SHALL 仅接受 S、C 或证据不足作为 DL 值。新结果须在预检和追加时校验，已有不合规记录须保留原始存储和身份，禁止计入可用结果。

#### Scenario: 非法等级
- **WHEN** 合成结果的 DL 为 A 或 B，其余字段与证据结构完整
- **THEN** 预检和追加均拒绝，不登记该次结果

#### Scenario: 只读核查原结果
- **WHEN** 精确选中旧版 DL=A 或 DL=B 的历史成功记录
- **THEN** 当前结果及对应尝试均返回 missing_evidence，原因明确指出 DL 不合规，原值、证据、入口、版本和尝试身份保持不变

#### Scenario: 不足与止步
- **WHEN** DL=C 且同层 PT、LK 有观测，或无结构两项均不适用
- **THEN** 仅在 SF、TY、DN 均不适用时允许保存，DL 证据不足单列缺证

#### Scenario: 提示版本切换
- **WHEN** 控制端为全新版本提交合规结果
- **THEN** 登记 gt-blind-p2 与 G 绑定的摘要，已有 gt-blind-p1 的身份和内容保持不变
