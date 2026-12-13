第一轮隔离候选已完成定向、固定 33 和独立 60 自动回放。见 [实测记录](verification.md)。未勾选项含未完成的验收条件。

## 1. 基线与对照

- [x] 1.1 比对 K205–334 与 K266–334 的原带及 38.622–38.922，保存固定入口与完整自动入口回执，核对新增区间反应和候选分隔。
- [x] 1.2 冻结正例 001219 K481 与 ACM K495、反例 603308。用 [baseline.md](../unify-gt-structure-rating/baseline.md) 第 72、217、86 行核对三轮分布、重置后 97 根与三轮、K177 和 K183–185 同轮及启动不补轮。

## 2. 长包络资格实现

- [x] 2.1 实现结构归属、退离合并、分布检查，固定窗与价带分别验证首次失效原因。
- [x] 2.2 覆盖贴线合并、确认晚于返回、三轮集中末段、早段同价反应、多尺度冲突及多空镜像，检查轮次证据与资格输出。
- [ ] 2.3 验证有效备选独立重评、全部失败时保留同层 LK=A 并止步。定向复算正反例并核对保护正例零退步。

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
