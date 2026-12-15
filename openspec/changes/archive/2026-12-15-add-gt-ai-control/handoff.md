# C × G 控制端交接

从当前工作树根目录执行。控制端保管计划、锁清单、答复与回读，运行材料均不进 Git。仅将 **单次渲染的 stdout** 交给无历史、无工具的独立判读端。CLI 不调用模型，不自动选样或推断方向，不访问 8000。

## 计划

`plan.json` 为 UTF-8，以下仅展示字段。用已核验的库内训练 ID 和完整五字段替换占位。入口来自控制端已冻结的 `entry_context`，不得发送整条系统评级。批次有序，正式试点固定十例。CLI 接受 1–10 例以兼容小规模适配。冻结前排除重复及重叠事件。实际运行用唯一新版号和精确模型修订、推理参数描述，不能用占位值。

```json
{"version":"pilot-01","model":"<模型修订及参数>","cases":[
  {"stock_id":"<UUID>","entry":{"input_sha":"<完整行情SHA256>","entry_sha":"<前缀SHA256>","bar_number":2,"time":"2025-03-03 11:30:00","direction":"long"}}
]}
```

## 命令

先将 DB 指向隔离库，PLAN 指向计划路径，WORK 指向已有受控目录。默认从库同级 gt-holdout 读取四批 exclusion.json，异地存放时在 base 中加 `--holdout "$HOLDOUT"`。按批次目录名排序拼接原字节核对固定 SHA-256，核对批次、用途、93 个唯一 ID 和行情摘要。列表变化须重新核验代码中的可信摘要，命令不提供跳过校验选项。

```sh
set -eu
umask 077
export ZQ_SCHEDULER_ENABLED=0 PYTHONDONTWRITEBYTECODE=1
PY=/Users/stone/Code/github/stone0090/zq-trade/venv/bin/python
base=("$PY" scripts/gt_ai_control.py --db "$DB" --plan "$PLAN")
"${base[@]}" > "$WORK/lock.json"
L=$(shasum -a 256 "$WORK/lock.json" | cut -d' ' -f1)
N=1
P=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["cases"][int(sys.argv[2])-1]["packet_sha"])' "$WORK/lock.json" "$N")
one=("${base[@]}" --case "$N" --lock-sha "$L")
"${one[@]}" > "$WORK/message-$N.txt"
```

锁定后从可信控制记录沿用 L、N、P，不重建清单来消除校验失败。L 取 stdout 原始字节，不能增删换行。N 从 1 起。只传 message 内容，另核对其原始字节与锁内 render_sha。保管请求与响应映射，P 必须来自该请求，不能从模型回答提取。答复文件为 G 要求的原始 JSON 字节，无 Markdown 包裹，格式见 [prompt.txt](../prepare-gt-blind-pilot/prompt.txt)。顶层 grades、evidence 各含 dl、pt、lk、sf、ty、dn，每维证据含 reason、facts，每条事实含 bar、field、value。

```sh
answer=(--answer "$WORK/answer-$N.json" --packet-sha "$P")
"${one[@]}" "${answer[@]}" > "$WORK/preview-$N.json"
# 仅在授权写入的隔离库执行下一行
"${one[@]}" "${answer[@]}" --apply > "$WORK/receipt-$N.json"
"${one[@]}" --read > "$WORK/read-$N.json"
cmp "$WORK/receipt-$N.json" "$WORK/read-$N.json"
```

每次从当前库重建全批输入并比对锁。默认 mode=ro。预检校验 G 答复格式和行情事实，不预留写入资格。只有显式 --apply 配合已绑定的答复才以 mode=rw 开启写事务，增量建表、注册或核对配置、追加并比对回读后提交。重复结果、错版或错误引用拒绝。失败不写入无效答复。缺证结果封存且回读 missing_evidence。消息摘要及请求映射由控制端留存，C 表保留版号、模型、提示和规则摘要、入口与校验后的证据。校验不证明模型身份或语义正确。

B 负责 8000 GET，按同一 stock_id、version、entry 调 C.read_reference 并对照回执。尚未进行真实判读、真实写入或服务验收。G 的冻结规则和提示沿用原版，开发执行器的 medium 设置不改变试点的模型配置。

## 本轮定向验收

- `"$PY" -B -m unittest tests.test_gt_ai_control tests.test_gt_ai_labels tests.test_gt_blind_pilot` 通过 36 条，其中 CLI 8 条。港股日历依赖有 NumPy 弃用警告。写入、回滚、防覆盖只用合成临时库。
- `openspec validate add-gt-ai-control --strict` 通过。全量与发布由总控负责。
- 真实库仅 mode=ro，仅读取训练资格和冻结输入。每市场取一条训练样本，用倒数第二根和固定 long 做格式诊断，未用历史答案或真实系统评级选点。四批 93 条排除清单校验通过。CLI 生成锁后逐例渲染，3/3 与 render_sha 相符且无样本 ID。cn → CN / Asia/Shanghai，hk → HK / Asia/Hong_Kong，us → US / America/New_York。周期 1h，当地时间 YYYY-MM-DD HH:MM:SS。港股收市竞价保留交易日历收市后整十分钟的标签，16:10 通过、16:11 拒绝。以上不作为正式 GT 事件或评级结论，未保留真实输入。
