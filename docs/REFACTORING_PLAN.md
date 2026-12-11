# ZQ-Trade 工程重构路线图

本文档记录对 `zq-trade` 代码库审计后梳理的结构性重构建议。按**风险收益比**与**对线上评级的安全影响**划分为 P0–P3 四个阶段，后续可在不影响 GT 存疑迭代的前提下逐项推进。

---

## P0（高危架构债务）：收拢仓库外 10 层 `runpy` 热补丁链

- **现状问题**：
  - 当前线上 GT 评级脚本 [scripts/gt_rating_dn.py](scripts/gt_rating_dn.py) 通过 `runpy.run_path(...)['install'](runtime)` 动态加载 **近 10 层外部补丁**，硬编码依赖仓库外路径 `/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/...` 及外部 `release.json`（含千余个文件的 SHA256 锁定）。
  - 仓库内 `core/analyzer/` 自 11 月初未同步承载现行线上评级逻辑，导致代码不可独立迁移、Git 无法完整追溯真实规则、任何局部修改容易引发“按葫芦起瓢”式退步。
- **目标架构**：
  - 在仓库内新建独立、可读、纯函数化的核心模块（如 `core/rating_engine/`），将现行 `gt_rating_dn.py` 挂载链与外部依赖收敛进仓库内。
  - 删除对 `/Users/stone/Documents/Work/...` 绝对路径的运行时依赖，只保留可复算的本地版本指纹。
- **验收标准**：
  - 收拢前后，针对 GT 库全部存量样本（当前 336 条）在同一冻结输入下运行，六维评级字母、触发 K 线、价带坐标与关键字段输出 **100% 逐字段零差异**。

---

## P1（消除特例分支与目录膨胀）：规范 `gt_rating_basis.py` 与 `web/services/`

- **现状问题**：
  - [web/services/gt_rating_basis.py](web/services/gt_rating_basis.py) 中的 `saved()` 函数堆叠了 9 层 `if rating.get('...')` 特例分支直接派发到 `gt_rating_display.py`，每次规则修补都在累加硬编码特例。
  - `web/services/` 目前平铺了 **87 个 Python 模块**（含 `gt_*`、`scan_*`、`video_*`、`*research*` 以及 `scan_joint_m29/`、`scan_joint_m35/` 等阶段编号模块），业务边界模糊、导入路径杂乱。
- **目标架构**：
  - 将 `gt_rating_basis.py` 重构为基于版本/能力注册表（dispatch mapping）的统一回放接口，新版本只需注册处理器，不再堆叠 `if` 分支。
  - 按业务领域将 `web/services/` 逐步归类为子包（例如 `gt/`、`scan/`、`market/`、`research/`、`delivery/`），保留过渡期 re-export 避免破坏已有测试。
- **验收标准**：
  - `gt_rating_basis.saved()` 圈复杂度显著下降，且全套 `scripts/test.py` 18 组隔离测试全绿。

---

## P2（脚本与测试资产收敛）：清理历史脚本并统一 CI 覆盖

- **现状问题**：
  - `scripts/` 存在 30 个顶层文件，混杂着阶段性脚本（如 `gt_rating_173.py`、`gt_rating_pt.py`、`gt_rating_lk.py`、`gt_rating_sf.py`、`gt_rating_ty.py`、`audit_scan_context_m31.py`、`audit_source_time_m32.py`、`fix_detail.py`、`batch_*.py`）与核心服务入口（`serve.py`、`test.py`、`backup.py`）。
  - `tests/` 下共有 127 个文件，但 [scripts/test.py](scripts/test.py) 与 GitHub Actions CI（[.github/workflows/application-tests.yml](.github/workflows/application-tests.yml)）仅执行其中 18 套核心应用套件，其余测试的维护状态与有效性缺乏定期校验。
- **目标架构**：
  - 梳理 `scripts/`，将已退役的阶段/迁移脚本移入 `scripts/archive/` 或移除，只保留日常运维与标准验收入口。
  - 盘点 `tests/` 中剩余 109 个测试文件，把有价值的 GT 规则契约与回归测试归并入独立快跑套件并接入 CI。
- **验收标准**：
  - `scripts/` 顶层保留清晰入口清单；CI 覆盖所有有效核心引擎与应用层契约测试。

---

## P3（运行态资产自动治理）：图表缓存与环境变量标准化

- **现状问题**：
  - `charts/web/` 长期积累了大量历史生成物（超过 6 万个文件、约 5.6 GB，其中 `provider_sources/` 占 ~2.7 GB、顶层未入库孤儿 PNG 约 854 MB），缺乏自动回收机制。
  - 启动参数过去依赖外部环境注入，曾因脏环境变量 `ZQ_LOG_DIR` 末尾带换行导致自动生成 14 个 `logs\012...` 畸形目录（已在本次基础整顿中通过 `web/config.py` 校验阻断）。
- **目标架构**：
  - 增加安全的图表/日志定期清理脚本（如 `scripts/cleanup_runtime.py`，支持 `--dry-run`），按数据库真实引用 (`stocks.chart_path`、`scan_results.chart_path`) 与保留天数安全回收孤儿图与过期来源图。
  - 将本地 `8000` 服务标准启动参数固化为受控配置/LaunchAgent 模板，避免手动拼接临时环境变量。
- **验收标准**：
  - `--dry-run` 与实测清理可准确识别未引用资产，运行态磁盘占用长期保持可控。
