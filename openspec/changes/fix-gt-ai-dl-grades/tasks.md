## 1. C 的 DL 校验
- [x] 1.1 统一预检、追加和回读，隔离不合规历史，切换新登记的提示版本。
- [x] 1.2 合成测试验证身份与存储不变，记录定向测试及集成边界。

## 验收与交接
- 在本树以主仓 venv/bin/python 执行 `-B -m unittest tests.test_gt_ai_labels tests.test_gt_ai_control`，禁调度，28/28 通过。香港日历依赖有 NumPy 弃用警告。仅合成内存库与临时库。
- 旧版模拟记录启用 query_only 后分别精确读取 DL=A、B，核对顶层和尝试的状态、原因、版本配置、原值、证据和时间，并比较读取前后 SQL 转储相同。DL=C 同层存在缺证时保留缺证，后续仍止步。
- `openspec validate fix-gt-ai-dl-grades --strict` 通过。未接触真实记录，未执行全量或上线。B 应以回读 status 过滤可用结果，不能直接数表内 computed。新版本真实登记须在 G 的 p2 模板及摘要集成后进行。
