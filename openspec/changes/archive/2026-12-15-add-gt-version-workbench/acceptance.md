# M1-B 对照工作台验收 · 2026-12-14

## 交付边界

从 `9984be91` 开发。开始时仅 GET 本机 8000 的健康页与评估页，状态正常，页面版本 `ac2ef26f108e` 与工作树引擎相符。未重启、发布或改动 8000。以下结果来自隔离合成库，未取真实样本、不对评级效果下结论。

- 原首页和 `/v1` 共用稳定页，标明代码所带引擎摘要。保留原链接及稳定页原有功能。
- `/v2` 仅取新版回执。未接入时显示未计算与共享裸图。`/compare` 在同一只读事务内读取主库 GT 列表和选中样本。参数为 `sample`、`q`、`market`、`release`。可选活动绑定及库中已有的 V1 发行摘要，不根据名称猜封板版本。无匹配回执不借用其他版本。
- `/compare?mode=self` 两侧复用同一已存 V1，仅检查展示，未执行两次独立评级。无可比较判据时，即使六维同档也不推断全部一致。
- 先校验样本、冻结小时行情、原始来源、截止及入口前缀，再依次比较入口、PT 价带、各维明确判据和档位。维度顺序为 PT、DL、LK、SF、TY、DN。第一处差异仅覆盖有证据的字段。已有 V1 判据的解释性文字仅展示。双图共享坐标和冻结序列，各自标出收线、价带。无回放、无实时补行情、无图表写缓存。
- 首版只含主库 GT 自动结果。固定入口诊断、关注事件和留出集未接入。

## C、D 集成

在 `web/services/gt_workbench.py` 对接 `read_annotation(conn, stock, snapshot)` 与 `read_v2(conn, stock, snapshot)`。仅取已存结果，参数为当前只读连接、单条样本摘要和已核验快照副本。C 独立参考不参与评级差异。D 未迁移的维度留空。两个入口目前都返回 None。测试构造参考 `tests/test_gt_workbench.py::receipt`。

| 字段 | 校验 |
| --- | --- |
| stock_id、cutoff | 对应主库样本 ID 与 kline_end_time |
| input_sha、source_sha | 快照 SHA256 与派生前的来源 SHA256，未派生时两者相同 |
| version、release | C 或 V2，独立版本的 64 位小写十六进制摘要，禁止使用现有 V1 发行摘要 |
| entry | 使用 gt_rating_display.entry_context 规范化，含 input_sha、entry_sha、从 1 开始的 bar_number、time、direction。必须匹配各自冻结前缀 |
| grades、pt_band、criteria | grades 为小写维度字典，允许部分字段。可选正数上下界数组及可直接比较的稳定判据值。至少一类需有证据，避免把讲解文案当判据 |
| 缺省及异常 | None 表示未计算或暂无标注。校验不通过显示缺证。明确 status=failed 或读取异常显示失败 |

集成时由 C 映射明确的标注来源和版本，不猜测未知历史版本。D 如仅有结构事实，可传空 grades 与可校验的价带。不得将固定入口的诊断或旧规则回放工具的同名版本当作新版自动回执。

## 验证记录

使用主仓绝对路径的 venv/bin/python，PYTHONPATH 指向本工作树，已核对 web.app 与 core 的实际加载路径。禁用调度和标注导入，不链接主库或图表目录。

1. `scripts/test.py` 全部 27 组离线套件通过，含新增服务 9 项、页面 7 项。可单跑 `-m unittest tests.test_gt_workbench tests.test_gt_workbench_pages`。覆盖无效摘要、日线拒绝、派生证据、丢失或损坏的可选判据、版本错配、失败、方向差异、同档不同带、同带不同档、标注隔离和写方法 405。
2. 用 `seed(conn)` 在空临时 SQLite 创建合成甲、乙，隔离 Uvicorn 仅监听 127.0.0.1:18102，关闭 lifespan。Chrome 158 实测鼠标和方向键联动、筛选 TEST 与美股、切换另一个已存发行、自检两图像素一致、返回对照、切至 V2 再返回、展开摘要。核对 1440、960、390、320 像素宽度无页面横向溢出。交互只发本地 GET，无 API 请求，库文件前后逐字节一致，验收服务已停止。
3. `openspec validate --all --strict` 通过 9 项。暂缓单独上线，合并接线后再做真实回读与发布验收。

## M1-B2 · C 接线后回读

本节取代上文 C 占位适配说明。合并 C 首版 f01321b6 后直接调用 gt_ai_labels 的只读接口。D 入口仍独立。合成 SQLite 使用 C 的真实建表和追加函数，定向跑 tests.test_gt_workbench 与 tests.test_gt_workbench_pages 共 19 项通过，未发布。

集成后使用 `GET http://127.0.0.1:8000/api/gt/compare/ai?sample=<GT样本ID>&ai_version=<URL编码的已注册版本>` 逐条核对。可选 release 是 64 位小写十六进制的 V1 发行摘要，缺省为活动绑定。相同参数可用于 /compare。JSON 不接受重复或额外参数，缺必填、纯空白或非法 release 为 422，非主库 GT 或未知样本为 404。

| 200 响应字段 | 解释 |
| --- | --- |
| sample、ai_version、input_sha、cutoff、release | 样本、指定的 AI 版本、冻结输入 SHA256（缺证为 null）、样本截止、选用的 V1 发行 |
| legacy | 历史 labels 原值或 labels=null，未知版本和入口保持 null |
| v1、v2 | C 按对应引擎自动入口查得的独立 AI 参考，均含 source、stock_id、version、status、attempts。不是引擎评级 |
| v1.entry、v2.entry | 有效时包含 input_sha、entry_sha、bar_number、time、direction。缺少本侧已核实入口时无法取参考 |
| 各侧 config、attempts | 已注册且入口有效时返回模型、提示版本、提示及规则摘要和配置时间。尝试按追加顺序，最新一次字段同时出现在该侧顶层 |

仅 status=computed 且入口与目标一致才可读取该侧 grades 和 evidence.bar_numbers、evidence.reason 作已计算参考。failed 见 reason，missing_evidence 为资格、行情、入口或结果缺证，not_computed 为无匹配记录或未注册版本。未接 V2 时 v2 缺入口，不借用 v1。只读查询不注册、不建表、不触发标注。上线前由总控核实封存排除清单，并逐例验证真实回读。

## M1-B2 · 正式 GT 坐标

合入 E 的 473454ed。V1 通过档经 chart_coordinates.read(..., gt=True) 读取绑定正式坐标，与已存判据和内嵌标记交叉检查。可沿用无冲突的既有价带，缺失或冲突时提示并保留等级。候选标记不作正式价带。未调用 prepare_gt 或 replay。自检仅显示一次 V1 入口 AI 参考。

隔离运行 tests.test_gt_workbench 与 tests.test_gt_workbench_pages 共 21 项通过，包含真实格式的合成坐标、损坏、错版、冲突及缺证。单项 OpenSpec 严格检查通过。未运行全量，未发布，未触碰生产数据。
