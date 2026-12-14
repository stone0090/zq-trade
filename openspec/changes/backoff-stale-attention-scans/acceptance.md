# F · V1-SCAN-01 关注扫描验收

## 只读取证

2026-12-14 晚，分支起点 `9984be91` 与 V1 标签 `1b102c17` 的 web、core 无差异。8000 GET `/api/health` 返回 ok，调度已运行，GET `/annotations/evaluation` 显示 `ac2ef26f108e`。本机 SQLite 以 mode=ro 打开，按上海本地 created_at 统计至取证时。全是 scheduled，58 次中 10 次完成、48 次跨交易日过期。13 个不同标的中 10 个有成功结果，含 9 只 A 股和美股 ZTS。ZTS 的结果数据时间为美东 12 月 9 日 15:30。只代表样本期已派发任务。

|代码|成功/任务|最后完整小时收线（纽约）|Yahoo regularMarketTime（UTC）|源原件 SHA-256 示例前 16 位|
|---|---:|---|---|---|
|WBD|0/16|10-05 16:00|10-05 20:00:01|075391da7f74f682|
|PSKY|0/16|10-05 16:00|10-22 20:00:00|557d164e253834ff|
|KVUE|0/16|10-30 16:00|10-30 20:00:02|9b8b2b230f0af77e|

复算使用以下只读查询。按 symbol 且 HTTP 观察时间转上海后落入 started_at 至 finished_at 关联 `charts/web/provider_sources/*/http.json`。48 次各唯一匹配一个原件，原件没有任务外键。逐个核对 response.body 的 SHA-256、代码、时区和粒度。全部是 query1.finance.yahoo.com 的 HTTP 200，参数 range=3mo、interval=1h、includePrePost=false。使用原始响应的 _parse_yahoo_chart、provider_observed_through、validate_hourly_data、completed_bars(us,start) 和观察时间复算，analysis_mode 对 48 条全部抛出原过期错误。失败在 finish 之前，均无合格 receipt.json。PSKY 的元数据时间晚于最后 K 线，不能把它当作收线。普通缓存仅 KVUE 有旧记录，不能通过十二月时效校验。

```sql
SELECT t.symbol, t.state, r.source, l.day, t.created_at, t.started_at,
       t.finished_at, t.error_message, t.stock_id
FROM analysis_tasks t
JOIN scan_run_layers l ON l.run_id=t.scan_run_id
JOIN scan_runs r ON r.id=l.run_id
WHERE l.layer='attention' AND t.created_at>='2026-12-08'
  AND t.created_at<'2026-12-15'
ORDER BY t.created_at, t.symbol;
```

## 证券与交易时钟

三只代码仍 enabled、other，本机 security_status_evidence 均无记录。公开资料与各自停更日一致，本分支未把外部信息写入证券状态或映射。

- [Nasdaq WBD 合并公告](https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-710)显示 10 月 6 日停止交易，7 日起暂停上市交易。
- [发行人合并公告](https://ir.paramount.com/news-releases/news-release-details/paramount-completes-acquisition-warner-bros-discovery-creating/)及[原代码变更文件](https://www.sec.gov/Archives/edgar/data/2041610/000110465926113573/tm2626909-1_424b5.htm)说明 PSKY 于 10 月 6 日转至纽交所并改用 SKYD。
- [纽交所提交的 KVUE 通知](https://www.sec.gov/Archives/edgar/data/876661/000087666126000879/ruleprovisionnotice.htm)确认 11 月 2 日因合并停牌。

按应用美股 XNYS 日历，12 月 8–11 日北京时间 05:10 的四次扫描，各自对应前一日美东 16:00 收盘。12 月 12 日 05:10 至 14 日 22:00 属于同一个周末盘前窗口，全部期望 11 日美东 16:00，下一窗口从北京时间 15 日 05:10 开始。无证据指向交易日历错误或普遍数据源故障。

按 stock_id、day 对照 scan_daily_targets，每只每日失败次数依次为 1、1、1、1、4、4、4。scan_sweep_history 记录后三天每天派发 12 次，派发 errors 为 0。原自动入口按 stocks.next_scan_at（失败最多退避 60 分钟）选取，并按本机日期限制每日最多 4 次，跨午夜重置。日账本 retry_at 另按当日失败数计算，未决定实际派发。周末 36 次失败仅 3 个不同的标的与参考小时组合，重复 33 次。历史没有逐分钟股票排程快照，不能仅从现表还原前四天为何各只尝试一次。

## 隔离恢复验证

用主仓绝对路径的 venv/bin/python，确认 web 和 core 均从本工作树导入。设置 TZ=Asia/Shanghai，临时库、临时图表与缓存，关闭调度、导入和研究，禁用 socket 外连。无生产写入。

- 只读取 ZTS 在 12 月 10 日 05:11 已成功任务的 response.body 并按 http.json 验 SHA-256。冻结请求时间，以本分支普通扫描上下文调用 normal_scan.analyze，返回 attention-v4、closed、美东 12 月 9 日 15:30，与历史收线相符。只复核取数和扫描，历史任务上下文与本分支实现标识不同，未做评级一致性比较。
- 在临时库用 submit_scan 与 AnalysisTaskManager.run_task 同步执行，不启动后台线程，禁用 shadow 请求。将同一响应在内存中的 regularMarketTime 限到前一交易日收盘以模拟延迟，12 月 10 日 05:11:01 和 05:13:01 依次拒绝，自动到期改为 11 日 05:10。05:15:01 显式选中复查时恢复未修改的 HTTP 数据，任务 completed，scan_results 从 0 增至 1，scan_failures 从 2 降到 0，scan_error 清空，按正常节奏下次 17 日 05:10，notification_outbox 始终为空。整个过程使用本地响应替代 HTTP，未触发真实行情请求。
- 以上是隔离条件下的恢复能力验证。三只旧代码没有恢复新行情的证据，持续启用仍会在新窗口探测。是否停用旧代码或另建新标的需独立核对证券主数据，不能自动拼接历史。

## 退避验收与集成

- 新增 `tests/test_attention_stale_backoff.py` 7 项。合成美股标的，预置累计失败 100 和不含小时证据的旧记录。按周末实测分钟依次尝试派发，12 月 12 日 05:10 首次仍退避 60 分钟，06:11 相同过期再次失败后，到期时间与账本同步移至 15 日 05:10。随后十个原派发时点全部跳过，15 日 05:10 可派发。单标的同窗派发 12 → 2、重复 11 → 1。按三个标的同样条件折算，周末派发 36 → 6、重复 33 → 3。此为固定时点模拟，非生产效果或整周预测。
- 还验证首次 2 分钟退避、旧视觉待复核卡的窗口刷新、证据变化、下一窗口、手动恢复、日上限、soon 和研究豁免、日历异常。原时效函数未改，重复判据依靠现有错误字段中带版本的来源、收线和关注窗口，未来改过期文案应同步跑回归。
- 断网隔离运行 `venv/bin/python scripts/test.py` 成功。另以 unittest 显式加载 test_attention_stale_backoff、test_attention_scan、test_normal_quote_cache、test_normal_scan_entry_p80、test_premarket_schedule、test_scan_dispatch_boundary、test_two_layer_scan、test_hk_provider_buckets、test_scanner，合计 137 项通过。与脚本部分重叠，不累加。新文件需单独运行，未改公共测试清单。
- `openspec validate --all --strict` 通过 9/9。未推送、合并、上线或更改主库、标的、配置及调度。集成后复查扫描列表中来源、最后完整小时、参考小时、下次扫描时间与日账本。若第二次失败后供应商才恢复，自动发现会延迟至下个交易窗口，允许手动选中复查。达到日上限时沿用 retry_at 为空的原规则。无库迁移，回滚代码不会撤销已持久化的下次扫描时间。
