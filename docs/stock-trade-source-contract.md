# P19 股票真实价量来源与有界冻结取数

本阶段完成一个可重复执行的公开历史来源适配器，不改变交易资格、扫描、原有 GT 或模型配置。来源响应可解析、所选范围覆盖充分、可形成 POC 是三个不同的验收结论。

## 已实际验证

| 市场/来源 | 本次结果 | 缺口 |
|---|---|---|
| A 股/腾讯 sh600211 分笔页面 | HTTP 200，70 条明细，保存原响应 SHA | 无完整日期；页面序号并非已验证的交易所成交 ID；成交量单位及聚合粒度未获来源核验 |
| 港股/东方财富 00700 | 环境代理路径和单次直连路径均失败 | 当前网络无法取得响应；不能据此推断需要登录、付费或用户没有权限 |
| 美股/Nasdaq 公开 realtime-trades | HTTP 200，但逐笔 rows 为空 | 顶部总量、最新价等摘要不是逐笔价量 |
| 美股/Nasdaq 官方 2019-12-30 ITCH 归档 | HTTP 206，读取前 8 MiB；AAPL 8 条成交执行、1,190 股 | 仅该日早段、单一成交场所；不是当前冻结案例所需的完整结构区间 |

项目现有自动行情取数主要为 OHLCV。环境中已安装 akshare、efinance，但未找到现成的已认证股票逐笔适配器；未读取账户、密码或环境密钥。安装 SDK 不证明有合格行情权限。

## 使用

```sh
venv/bin/python scripts/capture_stock_trades.py \
  --day 2019-12-30 --symbol AAPL --cutoff 2019-12-30T09:30:00Z \
  --output /absolute/path/to/new-capture-directory
```

必须使用新目录，避免覆盖冻结证据。公开下载单次限制 1 KiB 至 8 MiB，连接/读取超时分别为 10/15 秒，禁用重定向。下载过程检查 Range 起点、长度与响应体，不涉及生产数据写入。

输出为 `raw.gzip-prefix`、`receipt.json`、`trades.csv`、`audit.json`。保留 HTTP 选定响应头、时间、范围、原始 SHA256、标准 CSV SHA256、原始消息号和偏移、纳秒、成交 match 号。Range 收齐不意味着完整归档收齐，SHA 一致也不等于已验证发布方全档校验和。

解析依据 [Nasdaq TotalView-ITCH 5.0 规范](https://nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification.pdf)：大端整数，价格四位隐含小数，日内纳秒，成交股数。E 成交价格来自对应的 A/F/U 活动订单；C 采用成交价并排除非 printable；P/Q 读取成交字段；B 在更正可获知的截止点内移除对应成交。价格为原生成交价，不做复权。逐笔单位 shares 不能与目录 round lot size 混为一谈。

重复 match 内容一致时记录并去重，冲突拒绝；零量/零价保留审计并排除；未知订单引用记录缺口，绝不使用收盘价代替；目标成交乱序拒绝，整体消息乱序计数；缺失不补造。截止点按纳秒比较，后到的成交和后到更正不会泄漏进截点。完整 gzip 内残缺消息拒绝，真实前缀解压尾部残缺单独记账。

America/New_York 为显式市场约定，已阅读的 TotalView 文档只注明日内纳秒，未据此声称专门核实其时区。完整时间基准仍属于资格缺口。

## 资格与下一步

适配器始终输出 `source_qualification=unknown` 和 `real_POC_eligible=false`。2019 年历史前缀不得附到 2026 年图表或 GT，不以少量成交的价格直方图冒充整段结构 POC。未接入自动交易提醒、未取得老师 GT、未做模型盲测。

下一步先为所需市场选择能够覆盖冻结图表完整日期区间的真实成交来源，核实可用权限、字段、价格口径、完整交易日与更正。如果选择授权产品，需要具体产品的数据权限及可导出的价量档案；本次未证明必须购买特定产品。拿到完整数据后，才评估场所覆盖是否适用于体系中的 POC 条件。

证据位于 `logs/plan-research/p19/`。工程测试全部使用明确的合成协议样本；实际 AAPL 另有独立 struct 读取器核对 8 条原始 E 消息的 match、纳秒、股数和订单价格。
