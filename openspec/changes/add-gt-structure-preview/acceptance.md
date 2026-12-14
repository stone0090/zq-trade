# M2-D 第二轮接入与验收

基于 D 首轮 `42501e4f`，合入 B `b7443126` 的本地合并提交为 `72ce7cf9`。以下接入代码由集成分支添加，本分支保持 B 文件原样。

## 接入点

在 `web/services/gt_workbench.py` 的 `build_workbench` 取得选中项、完成快照和来源核对后，在返回 page 前、同一只读事务内调用。模块内部需要用到工作台已有的校验函数，因此在函数内导入。仅在 compare 和 v2 展示，跳过 V1 自检及无选中项的情况。快照核验失败时保留 B 原有的错误展示。

```python
if mode in ("compare", "v2") and page["snapshot"] is not None:
    from web.services.gt_structure_preview import preview
    page["structure_preview"] = preview(
        conn, selected, page["snapshot"], page["release"]
    )
```

在 `web/templates/gt_workbench.html` 两张图的容器之后、六维表格之前插入独立卡片。工作台已有的 `w` 即 page，无需新增路由或脚本。

```jinja
{% if w.get('structure_preview') %}
  {% with structure_preview = w.structure_preview %}
    {% include "gt_structure_preview.html" %}
  {% endwith %}
{% endif %}
```

不要将返回值传给 `read_v2`、`_compare` 或自动评级图。保留 B 右栏未计算状态。无现场生成判据或补取行情的操作。

## 只读小样本

2026-12-14 取本机 8000 的 `GET /api/stocks`，参数为 `tag=训练集&page_size=8&sort_field=symbol&sort_order=asc`，按返回顺序全部纳入。逐例 GET 样本详情、`/evidence`、`/rating`、`/rating/cached-basis?input_sha=…`。本地对照采用主库只读连接，设置 query_only，核对 GT 成员、小时数据与 SHA-256、截止、系统发行 `ac2ef26f108e`、预测与等级、入口前缀、已存标记。只记录样本定位符及摘要前缀，完整值在库中。

| 代码 | GT ID 前缀 | 冻结摘要 | 入口摘要 | 已存 DL、PT 同窗 |
| --- | --- | --- | --- | --- |
| 00002 | 14edfc31 | d1e1c3d32ba3 | d1e1c3d32ba3 | 缺 |
| 000598 | e2b1abee | be08ba780afd | 1ceba20a0c16 | 缺 |
| 000736 | de6e2652 | 9e88f4e4415f | 2e0c4ef890e3 | 缺 |
| 000786 | 08c6f567 | 67f71b1a363e | 9838e37c9098 | 缺 |
| 000887 | 75a57741 | 9b21599dc9c8 | 91043b35b9df | 缺 |
| 000922 | 78a56434 | 225cd01f0195 | 225cd01f0195 | 缺 |
| 001219 | 253069e9 | 9cf85dee9fa4 | 8d7a92f54a1e | 有 |
| 002044 | 9c0eb82f | b66d75879ff2 | 91cd3c71f952 | 缺 |

8/8 样本详情、冻结包和已存 V1 系统评级回读一致。预览可计算 1/8（12.5%），缺证或不适用 7/8，执行失败 0/8。00002、000598 的 V1 PT 不适用。另 5 条缺少成对 DL、PT 坐标，其中 000786 同时缺少 TY 区间。这是该小批现有证据的可用率，不代表全库覆盖率或评级效果。

001219 使用 V1 已核 `reentered_parent` 提供的 K369–K480 和 12.516–12.664，做多评估 K481（上海时间 2026-08-10 10:30），TY 为 K478–K480。D 用几何中点 12.59 在历史截至 K477 的范围内独立测量。完成轮次的到达和退离分别为 K384→K385、K417→K418、K453→K455、K461→K467，未见确认破坏。几何轮次不能直接替代 V1 分组或用作判级。界面 K 编号从 1 开始，字典内的 `v1.entry.bar_number` 也是从 1 开始，其他窗口和事件索引从 0 开始。

## 回执

- `preview(conn, stock, snapshot, release)` 需要与 B 一致的 sqlite3.Row 连接，stock 为 selected 字典。release 为 V1 完整发行 SHA。固定输入的版本和动态计算的版本各自保留。
- `status=computed` 时，`v1` 包含发行、样本和输入绑定、入口、DL、PT、TY 与坐标来源，`evidence` 为 D 的完整几何回执，`center_source` 说明中点推导。只读已存结构化判据，不能用讲解文本补坐标。历史截止取父窗末端与 TY 起点前一根中较早者。
- `status=insufficient_evidence` 用 `missing` 逐项展示缺证或冲突，`status=failed` 用安全的 `reason` 展示执行异常。所有结果均为 `rating_status=not_computed`。

## 集成注意

- 传入已经由 B 核对过的 snapshot。服务会再查样本与原始输入绑定。B 在缺少直接 PT 标记或判据时会读取可选展示证据，D 为检查同源父窗和价带还会读取已存判据。两处只使用 saved，禁止调用 replay。若将来要合并读取，需在 B 的接口中保留结构化标记及验证来源。
- 预览在 K 线上按交易所本地收线时区计算，拒绝未核验的供应商时间戳。实测卡片的 6 个触价编号 K384、K417、K453、K454、K461、K464 合并为 4 轮。尚未完成退离只列接触，未确认破坏显示待核。页面自动判差仍由 B 处理。
- 本次没有将局部模板实际挂到路由，未验证已接线后的浏览器布局。未更改数据、标注、评级、服务或发布状态。此分支新增的测试不在 B 已有的 scripts/test.py 清单内，集成时显式运行。

## 验收结果

使用主仓绝对路径 venv/bin/python，在 D 工作树确认实际导入路径。临时数据、图表、日志、数据库和缓存目录，禁调度、导入、研究和外网连接。

- 合成隔离套件 `tests.test_gt_structure_preview` 8 项、`tests.test_rating_v2_structure` 10 项、`tests.test_gt_workbench` 9 项、`tests.test_gt_workbench_pages` 7 项，共 34/34 通过。另以严格 Jinja 环境验证未闭合接触和待确认破坏展示。
- 真实小样本 8/8 完成核验和局部模板渲染，主库只读连接 total_changes 为 0。无全库计算。
- `openspec validate --all --strict` 11/11 通过。
