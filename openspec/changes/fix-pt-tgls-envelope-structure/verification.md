# TGLS 长包络候选回放

2026-12-14，隔离分支 fix/pt-tgls-envelope-structure，起点 d9e1eb0d334529bbdbd31aa9b35442e2f9d2eb2e。正式摘要以本树 active_release.json 与冻结回执为准，设计稿中的长串有误。

- 封存版 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。候选一 short_platform.py SHA256 为 `dff6c8908954e621afb11fedb8e3572078c237c72ee3afbcf89685d5f83d9cb3`。
- 库内 243、固定 9+18+6、独立 60 共 336 条中，九个代码各命中一条 sqlite，四批留出夹具无同名样本。tests 下未找到这九例的专用 PT 冻结夹具。使用脚本 inventory 的清单、库内 input_sha 校验和留出集封存卡片，封存 prediction 作为自动对照。六维排除参考缺失、不适用、未标注和待复核，整例要求所有可评项命中。improved/regressed 按单例平铺命中数增减计，机会四档单算，diff 包含 reason。
- 主库 mode=ro 在沙箱内打开失败。源无 WAL 时用 macOS cp -c 将数据库克隆至本工作树，诊断及回放连接仅指向该只读副本。临时入口从 scripts.replay_pt_acceptance 导入 main，仅将其 connect 指向副本，其他输入仍用指定 --data-dir。未改主库或发布文件，未启动 8000。
- 复现时对 scripts/replay_pt_acceptance.py 统一使用 `PYTHONDONTWRITEBYTECODE=1 /Users/stone/Code/github/stone0090/zq-trade/venv/bin/python -B`，参数 `--data-dir /Users/stone/Code/github/stone0090/zq-trade/data --unsealed-candidate --workers 8`，依次追加 `--ids TGLS,001219,ACM,603308,600535,002877,NMAX,600831,BWA`、`--suite fixed33`、`--suite independent60`。临时输出未纳入 Git。

## TGLS 双窗及单因素

冻结 SHA256 为 `c409155930089d0f5c78f8c62b4882b5572db8b74415de73bb1ef0d6a11565ef`。下表 K 从 1 起算。局部窗 K266–334 仅 69 根，实际父窗 K205–334 共 130 根。两者使用同一 K335 启动边界与前缀摆动。

|价带|窗口|触点|候选分隔|宽松上限|
|---|---|---|---|---|
|38.85199966430664–38.987996673583986|两窗相同|275、281、294、324–325、330|286、322|3|
|38.622–38.922|长窗|239、275–276、281、288–291、293–295、315–316、323–325、330|252、309|3|
|38.622–38.922|局部|长窗去掉 239|309|2|

1. 归属单测。要求同一活跃阶段在前后两段都有完整返回，且收盘范围重叠。原带新增区最高 38.6349983215332，零反应，首失效 no_prefix_return。宽备选有 K239 反应，但同中心常规带 38.644–38.900 无前段反应。参照 waiting_platform_replacement 的双带验证，本实验假设仅扩大边界获得的前段历史不足以归属同一结构，故独立否决 padding_only_prefix。此假设还需更多训练对照。
2. 退离单测。按带宽使用 gt_platform_evidence.group_retests，原带轮首 K275、294、324，整根退离 K282、295，低点 K286、322 分别在 K288/288/290、K323/323/324 确认。后者有 K324 开盘先于触价的证明。无开盘证据的旧接口会返回不确定。宽备选多尺度冲突，精确轮数与跨度均为证据不足，冲突本身不判 C。
3. 分布单测。原带间隔 19、30，跨度 49，覆盖 49/130（37.69%），首轮前空白 70 根超过跨度，单独失效。沿用 pt_min_touch_interval=20 作为平均间隔工程假设，未按固定等分切窗。001219 K384/417/453 间隔 33、36，ACM K394–490 为 97 根，603308 K177 和 K183–185 同轮且 K215 启动不补轮。依据 baseline.md 第 72、217、86 行，单测用受控摆动复现这些条件，真实冻结评级另见定向表。
4. 固定入口沿用 dl_recover_balance 的 request 上下文及 rate_market，目标取封存原生坐标。TGLS 固定和自动均 K337 long，封存 S/A/A/2nd/C/不适用，候选 S/C/A/不适用/不适用/不适用，均近两周没机会。001219 与 TGLS 的参考机会为近1周有机会，原有分组差异未消除。

## 自动入口实测

|套件|版本|六维平铺|整例全对|机会分组|差异 / improved / regressed|
|---|---|---|---|---|---|
|target|封存|35/36 (97.22%)|8/9 (88.89%)|7/9 (77.78%)|—|
|target|候选|36/36 (100.0%)|9/9 (100.0%)|7/9 (77.78%)|1 / 1 / 0|
|fixed33|封存|40/66 (60.61%)|25/33 (75.76%)|24/26 (92.31%)|—|
|fixed33|候选|40/66 (60.61%)|25/33 (75.76%)|24/26 (92.31%)|0 / 0 / 0|
|independent60|封存|60/68 (88.24%)|52/57 (91.23%)|56/57 (98.25%)|—|
|independent60|候选|60/68 (88.24%)|52/57 (91.23%)|56/57 (98.25%)|0 / 0 / 0|

### 定向全表及两套件全部差异

|集合|代码|ID|封存|候选|可评项命中变化|差异字段|
|---|---|---|---|---|---|---|
|target|002877|106b86fc-aacc-4bbe-9c6b-bb8525c83283|K470 long S/A/C/不适用/不适用/不适用 近两周没机会|K470 long S/A/C/不适用/不适用/不适用 近两周没机会|neutral|—|
|target|001219|253069e9-267f-484e-b654-ea9f1e541114|K481 long S/A/B/2nd/C/不适用 近两周没机会|K481 long S/A/B/2nd/C/不适用 近两周没机会|neutral|—|
|target|BWA|2eadd72f-e1a1-4b2f-a2bf-7ee297f05c21|K480 long S/A/C/不适用/不适用/不适用 近两周没机会|K480 long S/A/C/不适用/不适用/不适用 近两周没机会|neutral|—|
|target|603308|4ed3e164-9b36-42f6-ae94-5b7fffd9eda9|K217 short S/C/B/不适用/不适用/不适用 近两周没机会|K217 short S/C/B/不适用/不适用/不适用 近两周没机会|neutral|—|
|target|600535|4efe8702-a112-5b97-82cd-852ef4e38dc4|K240 long S/B/B/2nd/C/不适用 近2周有机会|K240 long S/B/B/2nd/C/不适用 近2周有机会|neutral|—|
|target|ACM|5476ab89-08f2-4854-8765-bc7cd4c5c904|K495 long S/B/B/1st/C/不适用 近2周有机会|K495 long S/B/B/1st/C/不适用 近2周有机会|neutral|—|
|target|600831|7d40dbef-9112-4da6-b673-4c07fc5459bd|K351 long S/A/B/2nd/C/不适用 近两周没机会|K351 long S/A/B/2nd/C/不适用 近两周没机会|neutral|—|
|target|NMAX|b72ac379-c7a2-44a6-9493-1ecdc6f8d6d6|K495 long S/A/A/2nd/A/S 近1周有机会|K495 long S/A/A/2nd/A/S 近1周有机会|neutral|—|
|target|TGLS|d85b61d9-65df-422c-99c0-cab3c8f2b33b|K337 long S/A/A/2nd/C/不适用 近两周没机会|K337 long S/C/A/不适用/不适用/不适用 近两周没机会|improved|grades,reason|

## 门禁及边界

- 第 1 轮定向约 13 分钟，improved 仅 TGLS（PT A→C，SF 2nd、TY C 变不适用，原 TY 原因清除），regressed 无。其余八例和 93 例留出集均无脚本可见差异。fixed33 约 17 分钟、independent60 约 21 分钟，单套件耗时较长，按约定未跑 regression276。仅设计例净增，停止迭代，未开启第二轮。不能据此宣称库内其余 234 例无退步。
- 新增单测 8/8。设置 PT_SNAPSHOT 指向只读副本、PT_RECEIPT 指向定向 --output 文件后，用上文 Python 前缀运行 `-m unittest discover -s tests -p test_pt_envelope.py`。未提供输入时两项冻结检查跳过。openspec validate --all --strict 通过 8/8。
- 同前缀执行 scripts/test.py 在 test_rating_parity.py 停止，16 项中 3 个失败断言（迁移预载与 input_sha、entry_sha 两项摘要异常测试）。正式清单 875/876，仅 short_platform.py 摘要不符，提前触发校验。未跳过校验宣称通过，后续仍需重新封存并复验。
- 候选仅对原有短窗否决路径做实验。沿用原有无重叠候选、独立带保护、穿越恢复及原生控制门禁。有效或未决备选可阻止否决，尚未将有效备选重新绑定到全链并输出新的实际字母和转换依据。未进行三套全量固定入口及完整证据字段对比，未满足发布要求。

### 固定入口来源与提交位置

TGLS 封存固定入口取自指定 wave1_t2_300140_tgls.md 的同版冻结诊断，候选固定入口为本次独立实跑。附加的封存固定入口逐调用跟踪因开销过高停止，只完成 002877、001219、BWA，三例均与各自封存自动 prediction 一致。这个诊断没有替代或中断上表的自动回放。

原工作树的共享 Git 索引锁写入被沙箱阻止，提权请求失败。提交保存在隔离目录内同名分支的本地副本，bundle 依赖本页列出的起点。原分支指针未移动。
