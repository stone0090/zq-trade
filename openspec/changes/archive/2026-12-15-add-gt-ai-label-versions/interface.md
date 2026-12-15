# B 的参考版本接口

使用 `from web.services import gt_ai_labels as ai`。本分支无路由、后台任务或启动迁移。显式传递同一 SQLite 连接，事务由调用方提交或回滚。B 只需要读权限，GET 路径不能调用建表、注册或写入。

## 读取流程

1. 控制端核实 `gt_holdout.membership()` 来自本次封存的完整排除清单，仅含 `id`、`market_sha`，不读封存答案。校验批次、数量与封存摘要属于集成职责。清单缺失、为空或不可信时禁用。新参考仅支持主库训练集，历史 AI 入口独立。
2. 在同一读事务内调用 `ai.list_versions(conn)` 获取可选配置。未迁移返回空。由对照页显式指定一个参考版本，两侧共用。不要自动挑最新版本。
3. 对每一侧取 `gt_rating_display.entry_context(snapshot, prediction)` 已核验的五字段，传给 `ai.read_reference(conn, stock_id, version, entry, holdout=members)`。入口含完整冻结输入 `input_sha`、前缀 `entry_sha`、1 起算 `bar_number`、当地收线 `time`、`direction`（long / short）。图末可能晚于该收线。前缀按完整数据集截到第 K 根并改 cutoff 后计算，方向另行锁定。自动入口不同的两侧分别显示，禁止混入固定入口同例统计。
4. 读取结果包含 `source=ai`、`version`、`stock_id`、`status`、`attempts`。有效入口附 `entry`，已注册版本附 `config`。有记录时顶层带最新尝试的字段。时间为带 UTC 偏移的 ISO 字符串。仅按下表判定可比性，绝不从字段是否为空推断状态。

| status | 显示与使用 |
|---|---|
| not_computed | 未计算。有效入口下未迁移、版本不存在或无同键尝试，不能借用另一方向。 |
| missing_evidence | 缺证。资格、冻结行情或入口校验失败，或结果证据不足。即使有原值也不计分。 |
| failed | 失败。展示最近一次脱敏 reason 和时间，保留失败历史。 |
| computed | 已计算。grades 六个小写键 dl、pt、lk、sf、ty、dn，evidence 含 bar_numbers 与 reason。另经独立证据审查后才可作为评价参考。 |

历史 AI 使用 `ai.read_legacy(conn, stock_id)`。返回 `source=legacy` 和原 `labels` 字段，缺行返回 `labels=None`，未知版本、模型、规则、提示和入口保持 None。只用于主库原始值展示，禁止视为新版、补齐入口或替代人工记录。人工原评与裁决由既有历史来源独立展示。自由文本按普通文本转义。

## 集成写入与权限

由集成迁移在显式事务里执行 `ai.migrate(conn)`，新增 `gt_ai_versions`、`gt_ai_attempts` 及索引和保护触发器。关闭接线即可回退，保留审计记录。注册、写入仅供授权控制端使用。每次注册或写回使用短事务，出现异常回滚。禁止持写锁等待模型。

- 版本配置包含模型精确修订、提示模板版本、模板字节和规则清单的 SHA-256 小写十六进制摘要。注册一次，模板原件和规则包另由控制端按摘要保管。控制端取已注册版本，核实运行配置与版本相符，冻结任务与入口映射，禁止用模型返回值替换版本或入口。
- `ai.blind_packet(conn, stock_id, entry, holdout=members)` 只返回 market、period、timezone、direction、bars。每根仅有 time、Open、High、Low、Close、Volume。仅该结果可交给盲标端。原始或已准备快照在控制端校验完整摘要，复用已有中美历史时间标签转换。标注端不可访问库、控制端、历史图表或候选输出。
- `ai.record_attempt` 写入时重新核对资格和冻结入口。失败仅传脱敏 reason，禁止存凭据或外部原始日志。证据引用从 1 起、不得越过入口，文字需逐维给出可复算事实，服务只校验结构和 K 号范围，语义及价位由独立复核人验收。失败可追加重试，一旦有六维结果即封存，含证据不足的结果亦须换版才能重做。重复注册、覆盖或删除会抛出 sqlite3.IntegrityError。

## 合成调用示例

以下片段使用 `tests/test_gt_ai_labels.py` 的三根合成行情和第二根入口，仅用于内存库。示意代码中的摘要与模型名称均为占位。实际执行流程见同文件测试。

```python
members = [{"id": "excluded-fixture", "market_sha": "0" * 64}]
version = "fixture-01"
with conn:
    conn.execute("BEGIN IMMEDIATE")
    ai.migrate(conn)
    ai.register_version(conn, version, model="synthetic", prompt_version="p1",
                        prompt_sha="a" * 64, rules_sha="b" * 64)

packet = ai.blind_packet(conn, stock_id, entry, holdout=members)
assert len(packet["bars"]) == 2
assert packet["bars"][-1]["time"] == "2025-03-03 11:30:00"
with conn:
    ai.record_attempt(conn, stock_id, version, entry, holdout=members, reason="timeout")
with conn:
    ai.record_attempt(conn, stock_id, version, entry, holdout=members,
                      grades=dict(dl="S", pt="B", lk="A", sf="1st", ty="B", dn="C"),
                      evidence=dict(bar_numbers=[1, 2], reason="K2 收盘高于 K1"))
ref = ai.read_reference(conn, stock_id, version, entry, holdout=members)
assert ref["status"] == "computed"
assert [a["status"] for a in ref["attempts"]] == ["failed", "computed"]
```

示例只展示存取协议，两根合成行情不足以支持真实六维判定。试点的逐维证据、隔离和解盲要求见 [pilot.md](pilot.md)。
