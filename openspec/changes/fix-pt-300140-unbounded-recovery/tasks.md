隔离候选已完成两轮并止损，详见 [verification.md](verification.md)。原版固定入口沿用既有记录，未重封。

## 1. 基线与对照

- [ ] 1.1 封存 K229 的固定入口与完整自动入口回执，核对 52 根短窗、原带、重置区间及保存的六维。
- [x] 1.2 建立连续越界、单根越界、仅影线越界、普通末次试价、独立恢复、有效直接启动及多空镜像的单因素测试。复用 `tests/test_gt_library_list.py:147–161,163–208,221–230` 的已有覆盖。
- [x] 1.3 核定保护对照 002271 K485、US-R08 K376、ACM K495、603290 K233、HCC K495 的预期回执，证据见 [baseline.md](../unify-gt-structure-rating/baseline.md) 第 64、104、217、452、597 行。

## 2. 恢复资格实现

- [x] 2.1 在短窗检查中实现风险与恢复判断，用单因素测试验证三种资格结果及启动根截断。
- [x] 2.2 逐条验证两条低位备选的结构归属、重置和回访，补齐独立价带保护测试。覆盖有效备选重评及全部失败的原生控制复算。
- [x] 2.3 定向复算保护对照，核对 600332 K237 保留 PT=C、LK=B 和后项止步，确认退步数为零。

## 3. 独立回放与放行

- [ ] 3.1 先建设 `scripts/replay_pt_acceptance.py` 或复用经验证支持以下三套样本的统一入口。绑定封存基线 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366dec327728b866fbbbdf`、候选版本和原冻结输入 SHA，验证样本清单与原评估入口。`scripts/verify_rating_parity.py` 目前锁定 `e8376b032a7d`，复用前须支持本次基线及候选。
- [ ] 3.2 单独应用本变更后执行以下三套回放及工程检查。固定 33 为 9+18+6，独立 60 单列，276 回归为库内 243 加固定 33。脚本路径为待建设接口，若复用统一入口，登记并实际执行覆盖相同样本与断言的命令。
- [ ] 3.3 提交完整自动入口与固定入口的逐例差异清单，比较坐标及方向、六维、适用性、机会档和证据。保护正例退步数必须为零。分别报告六维平铺准确率、每例所有可评项全对率、机会分组准确率的分子、分母及百分比。两项变更各自完成独立基线、回归及差异审查后再合并。

```bash
export PYTHONDONTWRITEBYTECODE=1
venv/bin/python -B scripts/replay_pt_acceptance.py --suite fixed33
venv/bin/python -B scripts/replay_pt_acceptance.py --suite independent60
venv/bin/python -B scripts/replay_pt_acceptance.py --suite regression276
venv/bin/python -B scripts/test.py
openspec validate --all --strict
```
