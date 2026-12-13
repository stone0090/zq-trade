# 300140 短窗 PT 隔离实验 · 2026-12-14

**两轮止损，拒绝放行。** 六个保护对照均未退步，目标按冻结人工参考少对 PT、LK 两项，整例净减 1。两个套件无增益。没有改标、改发布清单、写主库、部署或合并。需要重新审查备选价带归属及重评等级。任何后续发布均须另行重封、复验，本候选不建议重封上线。

## 基线和复现

- 工作树 fix/pt-300140-unbounded-recovery，起点 d9e1eb0d。design 与 tasks 中长摘要有误。实际 active_release.json、回放脚本 BASE、保存回执均为 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。未修改发布文件。定向原版严格校验回放 6/6 与保存预测一致。原固定入口基线引用 wave1_t2_300140_tgls.md，未重新封存。
- 300140 GT 700474e8-88d3-480e-8b9f-42ab1941c9a1，240 根小时线。输入 SHA `e7b3d84c047bb25c2e6ccfe4f43d366dec327728b8661364d28770ecd99b85b7`，入口 SHA `69426b1ef0fe36c93abc6ff116efd59284bf34eab508dcf808848bd69537ecbc`。两轮自动及固定原生候选 K229 short 均一致。固定诊断按原 rate 的 request 上下文设置 (228, short)，再调用 rate_market，不执行外层选点。
- 主路径 SQLite mode=ro 仍无法打开，先在无 WAL 时用 cp -c 克隆 zqtrade.db 至工作树 .ptcheck。临时入口仅将 replay_pt_acceptance.connect 指向该克隆，仍用原只读连接、库存、SHA 检查和打分。定向另由父进程接收完整回执，避免子进程写文件。holdout 从指定 data-dir 读取。七 ID 原请求报 Unknown US-R08，336 内也没有 K376 同入口。单独使用第四阶段/连续整理和启动开发裸图/US-R08.json，文件 SHA256 ac6a4cc9965069128bf03fd99e7b4912a46ce0b83a5e6804c130167c5f3d15f8。只保留 MARKET_KEYS，补 symbol=US-R08、schema_version=1、bar_time_convention=exchange_local_bar_end、price_adjustment=provider_native_unspecified。377 根原小时线，历史入口单独对照，不并入分母。
- 以下列出等价参数。直接读主路径须确保 SQLite 不会写主库旁文件。本次实际使用上述隔离克隆。测试的 PT_FROZEN_DIR 指向含数据库克隆的目录。

```sh
export PYTHONDONTWRITEBYTECODE=1
root=/Users/stone/Code/github/stone0090/zq-trade
replay_pt() {
  "$root/venv/bin/python" -B scripts/replay_pt_acceptance.py --data-dir "$root/data" --unsealed-candidate --workers 8 "$@"
}
replay_pt --ids 300140,002271,ACM,603290,HCC,600332
replay_pt --suite fixed33
replay_pt --suite independent60
PT_FROZEN_DIR=.ptcheck "$root/venv/bin/python" -B -m unittest discover -s tests -p test_pt_unbounded_recovery.py
```

## 两轮证据

工程假设为从原侧进入未结束接触，至少两根连续实体到远侧，其中至少一根越界收盘，启动前末收已回到边界内侧。持续收在远侧的直接启动不触发。仅在短窗截至启动前一根、启动即评估点时进入新路径。保留原完成穿越定义。恢复按多尺度转向确认，重置后两轮、无重置三轮，未确认分歧留待核。旧带风险和备选的资格分别记录。全失败才走原生控制并保留 LK，模拟控制测试覆盖该分支。

52 根短窗 K177–228，原带 5.105–5.135，K220–228 接触未完成。K224–228 连续实体越界，K224、225、227 越界收盘。无独立退离返回，K229 不补证。原带失败。按三个包络枚举同结构重叠边界带，去重后 10 条中 8 条失败。下列三条通过，后者来自原独立保护。表中均为一基 K。

|父窗|价带|重置|回访|第二轮原生重评|
|---|---|---|---|---|
|1–228|5.077–5.113|167–170|172–173、213|S/A/A/2nd/A/A|
|53–228|5.076–5.114|167–170|172–173、213|S/A/A/2nd/A/A|
|45–228 独立|5.035–5.063|164–167|169、225–226|S/A/A/2nd/A/A|

两条重叠带于 K174、214 退离，K190 转向于 K194、196、197 分尺度确认。第一轮按原枚举顺序取 K1 父窗，旧 LK 说明残留。第二轮逐一重评，通过时优先加入历史最少的重叠父窗 K53，更新 LK 说明。三条结果相同。父窗归属依据为既有包络提名、原生绑定和重评，不能证明人工同意改档。300140 不满足全部失败条件，未强制改 C。

## 实测对比

顺序 DL/PT/LK/SF/TY/DN。以脚本 score 的有效参考项计分，排除不适用、未标注、待复核及空项，整例至少一项可评，机会只计四组。improved/regressed 按逐例平铺命中数增减，均相对同一基线。两轮数据分别复算，数值相同。

|集合|版本|六维平铺|整例|机会分组|improved / regressed|差异|
|---|---|---|---|---|---|---|
|定向 6|基线|26/26 100%|6/6 100%|2/3 66.67%|—|—|
|定向 6|第一轮|24/26 92.31%|5/6 83.33%|2/3 66.67%|0 / 1|300140|
|定向 6|第二轮|24/26 92.31%|5/6 83.33%|2/3 66.67%|0 / 1|300140|
|fixed33|基线、第一轮、第二轮各自|40/66 60.61%|25/33 75.76%|24/26 92.31%|各 0 / 0|无|
|independent60|基线、第一轮、第二轮各自|60/68 88.24%|52/57 91.23%|56/57 98.25%|各 0 / 0|无|
|regression276|未跑|—|—|—|—|第一轮单套 17:14、18:51，第二轮约 13:24、15:58，按耗时条件收口|

|样本|入口|基线 → 两轮候选|机会档均不变|变化|
|---|---|---|---|---|
|300140|K229 空|S/B/B/2nd/A/A → S/A/A/2nd/A/A|近两周没机会|regressed，PT、LK，各 −1|
|002271|K485 空|S/B/B/2nd/A/A 保持|近两周没机会|无|
|ACM|K495 多|S/B/B/1st/C/不适用 保持|近2周有机会|无|
|603290|K233 空|S/B/B/2nd/C/不适用 保持|近2周有机会|无|
|HCC|K495 多|S/B/B/不适用/不适用/不适用 保持|近两周没机会|无|
|600332|K237 空|S/C/B/不适用/不适用/不适用 保持|近两周没机会|无|
|US-R08 库外|K376 多|S/A/B/2nd/A/A 保持|近2周有机会|无|

无 improved。两套自动入口坐标、方向、六维、分组和脚本提取的 reason 均无差异，未做全套固定入口或完整 basis 逐字段审计。没有新盲测结论。

## 工程检查

- 本次新增测试 5/5，含冻结自动回放、替代价带与独立保护、模拟全失败控制。复用 test_gt_library_list 的三项平台测试 3/3。
- openspec validate --all --strict 通过。scripts/test.py 两轮均止于 test_rating_parity.py，16 项中 3 失败。未重封的 short_platform.py 和 disjoint_protection.py 导致清单 874/876，迁移幂等及 input_sha、entry_sha 两项预期异常断言受阻，后续套件未运行。
- 最终 short_platform.py SHA256 c542a4bc6cd72b9d937fde27a39c31a58db74bc9018a4b04fc19f5ffcd5c5316，disjoint_protection.py SHA256 b8906792929f86fbb62d11bc04b90094e7eff7d706b40fd9484cf1c97e60f574。
