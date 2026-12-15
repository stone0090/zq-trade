# M2-D 固定入口回执与验收

工作树分支 `codex/v2-structure`，起点 `9984be91`。本机 GET /api/health 返回 ok，GET /annotations/evaluation 显示 `ac2ef26f108e`。V1 标签 `zq-v1-baseline-20261214` 指向 `1b102c17`。以下只用合成行情，不涉及 GT 样本、评级或交易资格。

## B 的接线约定

从 `core.rating_v2` 导入 `evaluate_structure`，用关键字参数调用。固定入口可同时展示多条候选带，保留输入顺序，不自动选择正式带。所有 K 坐标从冻结序列首根的 0 开始，含左右端点。

| 输入 | 约定 |
| --- | --- |
| sample_id、frozen_input_digest | 非空字符串。B 负责核验冻结包及样本归属，传原始样本 ID 与 evidence.sha256。内核只透传来源摘要，不读取全包核验。 |
| timeframe、bars | 只收 `1h`。把已核验 dataset.bars 的 time、Open、High、Low、Close、Volume 映射为 timestamp、open、high、low、close、volume。价格为正，量非负，数值有限，时间严格递增。上游保证周期、复权和数据完整性，内核不按时间差推断交易日历。 |
| evaluation_close、direction | 精确到冻结记录的收线，和 timestamp 同用带时区 ISO 8601 字符串，按 UTC 比较。上游必须先核对源时间表示及市场时区。缺失时不可猜测。方向为 `long` 阻力或 `short` 支撑。 |
| parent_window、history_end | [起点, 终点] 固定父窗，终点不晚于收线。history_end 是窗内最后一根可计入历史的 K，由调用方排除当前预热和启动。全窗计算极值与计数，仅截至 history_end 统计 PT。 |
| bands | 非空数组，每项提供唯一 name 和正价 lower < center < upper，均须来源于当时可见证据。使用候选实测带，不传宽搜索带。 |

结果为 JSON 兼容字典，`source=core.rating_v2.structure`、`version=1.0.0`。未调用时 B 标记 `not_computed`。调用后看 `status`，`computed` 表示证据已算，`insufficient_evidence` 表示输入缺证或不合规，`failed` 表示读取或执行异常。后两者带 reason 且 bands 为空。所有情况 `rating_status=not_computed`，不可转成字母或放行。

- `prefix_digest` 对从首根到评估收线的规范化 UTC 时间、浮点 OHLCV 做 SHA-256。更换外部包时来源摘要可以改变，即使前缀相同。
- `entry_digest` 同时绑定样本、来源、版本、外部摘要、前缀摘要、收线、方向、父窗、历史截止和有序候选带。用作 D 固定入口回执的标识。B 应单独保存双方共享的入口坐标，跨引擎对照时不要强求版本不同的回执哈希相等。
- `parent_window` 给出 start、end、count、high、high_index、low、low_index，极值并列取首次。逐带 `touches` 是符合方向的触价坐标，`departures` 给出完整退离根、当根 ATR 和收盘离中心的距离。连续多根满足退离条件可有多个见证，轮次数看 `round_count`。每个 `rounds` 项保留 arrival、touches、previous_departure 和 departure。未闭合的 `pending_touches` 不计轮次。
- 影线看 `wick_crossings`，实体收破看 `body_crossings`，历史跳空看 `gap_breaks`。已退离确认的破坏见 `confirmed_breaks`，未闭合看 `pending_break`。末次确认后只数完整回试 `recovery_rounds`、`recovery_count`。仅当存在已确认破坏、恢复达两轮、没有未闭合破坏，`recovery_sufficient` 才为 true。无破坏时显示无需恢复，未闭合时显示待核。数量达标也不能证明分布合理或平台有效。

## 合成调用

在仓库根、隔离环境下运行，示例生成器在独立测试文件中，生产代码无需依赖 tests。

```python
from core.rating_v2 import evaluate_structure
from tests.test_rating_v2_structure import example

request = example("TTdTDTD", direction="long")
receipt = evaluate_structure(**request)
assert receipt["status"] == "computed"
assert receipt["bands"][0]["round_count"] == 2
assert receipt["rating_status"] == "not_computed"
```

T 触价，D 向有效侧退离，d 仅轻微离带，B 实体向外收破，W 影线越带，I 整根在无效侧，R 从无效侧回穿。反射到相反方向时保持 K 坐标不变。

| 合成序列与单因素变更 | 实测 |
| --- | --- |
| TTdTDTD | 首轮触价 [0,1,3]，4 退离，5 再触，6 退离。另一条 109–111 带无接触。22 根连续贴线后退离仍只有一轮。 |
| IRdTD → IRDTD | 无效侧回穿后，轻微离带时为零轮，改为充分退离后在 3 返回，完成一轮。 |
| BDTDTDWDBDTDWD | 0、8 收破，分别在 1、9 确认，影线 6、12 不重置。累计三轮，末次破坏后仅 10 返回的一轮。 |
| BDTDTDIDD | 截至 5 已恢复两轮。6 历史跳空后暂停恢复结论，清空恢复列表。7 虽离带仍不足当根 ATR，8 才确认破坏。 |
| 同前缀改父窗、方向、历史截止或带宽 | prefix_digest 相同，entry_digest 改变。等价时区收线回执完全相同。 |
| 固定包标识和入口，追加极端未来根或让迭代器在收线后抛错 | 回执逐字段一致。修改前缀内成交量时两项计算摘要都变。 |

D 在样例中代表向有效侧明显退离的 K，仍需按当根 ATR 核验。历史跳空的程序定义为此前具备有效侧靠近证据，本根开收均越远沿。它只描述实体位置，不能证明影线无重叠或成交路径。

## 本地验收

- 使用主仓绝对路径的 venv/bin/python，PYTHONPATH 指向当前工作树，核对 core.rating_v2.__file__。临时数据、图表、数据库、日志和缓存目录，禁调度、导入、研究和外网连接。独立运行 `-m unittest discover -s tests -p test_rating_v2_structure.py -v` 对应的 discover 套件，10/10 通过。项目 scripts/test.py 为显式清单，集成时需另跑此文件。
- 上述调用样例已用正常包导入复算。以 TTdTDTD、DTDTD、22 次 T 后接 D、BDTDTDWDBDTDWD、BDTDTDIDD 做多空镜像，10/10 输入未变，退离根 ATR 与 core.utils.helpers.calc_atr 一致。前三组 6/6 完成轮次的 arrival 与 core.analyzer.platform._count_touches 的触价位置一致（中心 100、容差 1）。仅作现有几何实现的局部对照，未验证封存引擎整例一致性。
- `openspec validate --all --strict` 通过 9/9。未回放真实样本、跑全库或修改线上服务。未接 B 页面，未做自动父窗和选带、轮廓判级、DL/PT/LK 联合评级及下游资格。暂缓发布和归档。
