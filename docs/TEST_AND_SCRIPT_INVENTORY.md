# 测试与脚本盘点（里程碑 3 / P2）

实测日期：2026-12-12；解释器：`venv/bin/python`。当前 `tests/` 全部 **126 个 Python 文件**：124 个测试入口与 2 个 fixture 辅助模块；不沿用任务单的历史 127 个数量。所有文件均纳入下表，辅助模块的加载成功不代表执行了测试用例。

## 口径与结果

每个非核心文件独立子进程、独立 `TemporaryDirectory(prefix="zq-test-")`，工作目录为仓库根目录；单文件墙钟超时 30 秒，超时终止整个进程组。`socket.socket.connect` 与 `connect_ex` 均抛出断网异常（包括 loopback）；未下载依赖或行情。

`ZQ_DATA_DIR`、`ZQ_DB_PATH`、`ZQ_CHARTS_DIR`、`ZQ_LABELS_CSV`、`ZQ_LOG_DIR`、`ZQ_KLINE_DATA_DIR` 全部显式指向临时目录；调度、CSV 导入、计划研究与持仓研究开关均为 0。另加 Python 文件操作 audit 写入保护；数据库仍依靠显式环境路径与测试自身临时库隔离。字体缓存复制自本机现有缓存至临时 `MPLCONFIGDIR`，没有网络下载；扩展入口仅使用当次运行新建的共享临时字体缓存。

执行语义与原入口一致使用 `runpy.run_path(..., run_name="__main__")`。没有 `unittest.main()` 的文件额外通过 unittest loader 执行，防止空跑误报。保留原入口的 sys.path 语义，没有给旧测试补注入 `tests/` 路径；裸导入兄弟测试导致的 ModuleNotFoundError 如实记录为旧入口不兼容。未修改任何旧测试。

分类优先级：核心固定名单；外部路径/网络或本机服务资源依赖；30 秒超时；其余非零退出；纯离线通过。`external_dep` 中的端口绑定受限项是环境限制，并非断言业务代码失效。沙箱外复测请求返回 `approval request failed`，因此未声称这些项已完成沙箱外验证。

| 类别 | 数量 | 含义 |
|---|---:|---|
| core_suite | 20 | scripts/test.py 固定 20 套，整套验证通过 |
| pass_offline | 76 | 临时数据、断网下通过；含 2 个辅助模块（明确标注） |
| external_dep | 7 | 外部路径、行情网络或本机服务资源依赖 |
| legacy_fail | 22 | 旧接口、旧入口导入或历史断言失败 |
| slow_or_timeout | 1 | 30 秒未退出或重资源 |

## tests/ 逐文件实测

耗时为单文件子进程墙钟秒；核心入口沿用其整套运行，不伪造逐文件计时。所有 pass_offline 文件已第二轮逐文件复跑通过（含两辅助模块）；下表耗时为首次有效实跑值。

| 文件 | 分类 | 秒 | 原因 |
|---|---|---:|---|
| `entry_timing_fixture.py` | pass_offline | 0.042 | 辅助模块，离线加载退出 0；没有独立测试用例，不收录扩展入口 |
| `m35_fixture.py` | pass_offline | 0.04 | 辅助模块，离线加载退出 0；没有独立测试用例，不收录扩展入口 |
| `regression_test.py` | slow_or_timeout | 30.006 | 30 秒超时，进程组已终止；直接读取 data/labeled_cases.csv 并尝试真实行情，断网下不能完成，不收录扩展入口 |
| `test_analysis_chart.py` | pass_offline | 0.875 | 离线子进程退出 0 |
| `test_analysis_entry_directions.py` | pass_offline | 0.451 | 离线子进程退出 0 |
| `test_api.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_attention_scan.py` | pass_offline | 1.213 | 离线子进程退出 0 |
| `test_auto_dn_direction.py` | pass_offline | 0.403 | 离线子进程退出 0 |
| `test_calibration_source_scope.py` | legacy_fail | 0.724 | sqlite3.OperationalError: no such table: stocks；sqlite3.OperationalError: no such table: stocks；FAILED (errors=2) |
| `test_chartplayers_bridge_p51.py` | external_dep | 2.708 | 离线实跑通过，但 media_python() 使用 Work 视频分析环境，full_probe() 加载 /Users/stone/Code/chartplayers-downloader/downloader.py；不属于无外部路径依赖 |
| `test_chartplayers_register_p52.py` | external_dep | 0.289 | 依赖本机 HTTP 服务端口绑定；沙箱 PermissionError: Operation not permitted；沙箱外复测授权请求失败，未证实旧接口失效 |
| `test_component_independence.py` | pass_offline | 0.294 | 离线子进程退出 0 |
| `test_decision_contract.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_detail_actions.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_directional_attention.py` | pass_offline | 0.238 | 离线子进程退出 0 |
| `test_enhancements.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_entry_timing_window.py` | legacy_fail | 0.238 | ModuleNotFoundError: No module named 'test_workflow_fixes' |
| `test_explicit_structure_diagnostic.py` | pass_offline | 0.561 | 离线子进程退出 0 |
| `test_foundation.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_fresh_db.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_frontend.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_frozen_time_provenance.py` | pass_offline | 0.559 | 离线子进程退出 0 |
| `test_gt_annotation_review.py` | pass_offline | 1.691 | 离线子进程退出 0 |
| `test_gt_calibration_view.py` | pass_offline | 0.881 | 离线子进程退出 0 |
| `test_gt_candidates.py` | pass_offline | 0.831 | 离线子进程退出 0 |
| `test_gt_context_guards.py` | pass_offline | 0.129 | 离线子进程退出 0 |
| `test_gt_cutoff_revisions.py` | pass_offline | 0.836 | 离线子进程退出 0 |
| `test_gt_holdout.py` | pass_offline | 0.926 | 离线子进程退出 0 |
| `test_gt_input_preparation.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_gt_library_list.py` | pass_offline | 1.546 | 离线子进程退出 0 |
| `test_gt_rating_basis_registry.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_gt_regression_scoring.py` | pass_offline | 0.077 | 离线子进程退出 0 |
| `test_gt_replay_inputs.py` | pass_offline | 0.561 | 离线子进程退出 0 |
| `test_gt_samples.py` | legacy_fail | 1.909 | FAIL: test_frozen_input_chart_and_teacher_time_remain_distinct_and_verifiable (__main__.GTSampleTests.test_frozen_input_chart_and_teacher_time_remain_distinct_and_verifiable)；AssertionError: None != 'C'；FAILED (failures=1, errors=2) |
| `test_gt_time_anchor.py` | legacy_fail | 0.626 | FAIL: test_reanalysis_uses_actual_candle_not_requested_date (__main__.GTTimeAnchorTests.test_reanalysis_uses_actual_candle_not_requested_date)；AssertionError: 'error' != 'completed'；FAILED (failures=2) |
| `test_hk_provider_buckets.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_holding_entry_p75.py` | pass_offline | 0.673 | 离线子进程退出 0 |
| `test_holding_research.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_holding_scope_p58.py` | legacy_fail | 0.04 | ModuleNotFoundError: No module named 'test_holding_research' |
| `test_index_universe_p81.py` | pass_offline | 2.108 | 离线子进程退出 0 |
| `test_instrument_metadata.py` | pass_offline | 0.941 | 离线子进程退出 0 |
| `test_intent_qualification.py` | legacy_fail | 0.077 | ModuleNotFoundError: No module named 'test_intent_research' |
| `test_intent_research.py` | pass_offline | 3.262 | 离线子进程退出 0 |
| `test_label_source_revisions.py` | pass_offline | 0.82 | 离线子进程退出 0 |
| `test_market_time_edit.py` | pass_offline | 1.362 | 离线子进程退出 0 |
| `test_migration.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_missing_direction_contract.py` | pass_offline | 0.888 | 离线子进程退出 0 |
| `test_momentum_direction.py` | pass_offline | 0.242 | 离线子进程退出 0 |
| `test_momentum_observed_attempt.py` | pass_offline | 0.239 | 离线子进程退出 0 |
| `test_normal_quote_cache.py` | pass_offline | 0.787 | 离线子进程退出 0 |
| `test_normal_scan_entry_p80.py` | pass_offline | 1.291 | 离线子进程退出 0 |
| `test_opportunity_horizon.py` | pass_offline | 0.345 | 离线子进程退出 0 |
| `test_plan_costs.py` | legacy_fail | 0.04 | ModuleNotFoundError: No module named 'test_plan_research' |
| `test_plan_p02.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_plan_research.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_platform_band_width.py` | pass_offline | 0.724 | 离线子进程退出 0 |
| `test_platform_chronology_display.py` | pass_offline | 0.073 | 离线子进程退出 0 |
| `test_platform_event_chronology.py` | pass_offline | 0.242 | 离线子进程退出 0 |
| `test_platform_independent_retests.py` | pass_offline | 0.237 | 离线子进程退出 0 |
| `test_platform_recovery_guard.py` | legacy_fail | 0.073 | ModuleNotFoundError: No module named 'test_workflow_fixes' |
| `test_platform_terminal_gap.py` | pass_offline | 0.292 | 离线子进程退出 0 |
| `test_platform_test_episodes.py` | pass_offline | 0.238 | 离线子进程退出 0 |
| `test_preanchor_provenance.py` | legacy_fail | 0.074 | ModuleNotFoundError: No module named 'test_plan_research' |
| `test_premarket_schedule.py` | pass_offline | 1.206 | 离线子进程退出 0 |
| `test_price_cycle_phase_regression.py` | pass_offline | 2.348 | 离线子进程退出 0 |
| `test_price_cycle_structure.py` | pass_offline | 0.829 | 离线子进程退出 0 |
| `test_profile_workflow.py` | pass_offline | 3.603 | 离线子进程退出 0 |
| `test_profiles.py` | pass_offline | 0.24 | 离线子进程退出 0 |
| `test_provider_coverage.py` | pass_offline | 0.348 | 离线子进程退出 0 |
| `test_proxy_universe_p84.py` | external_dep | 1.994 | 含外部 Work 路径；离线子进程退出 0 |
| `test_pt_display_extent.py` | pass_offline | 0.392 | 离线子进程退出 0 |
| `test_pt_refine_coordinates.py` | pass_offline | 0.238 | 离线子进程退出 0 |
| `test_pt_refine_measurements.py` | pass_offline | 0.348 | 离线子进程退出 0 |
| `test_qualification_reader_p74.py` | pass_offline | 1.361 | 离线子进程退出 0 |
| `test_quote_endpoint_failover.py` | pass_offline | 0.238 | 离线子进程退出 0 |
| `test_regression.py` | legacy_fail | 0.039 | ValueError: 旧CSV回归入口已停用；请使用现有GT来源与历史冻结输入核验路径 |
| `test_release_evidence.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_release_guard_p83.py` | pass_offline | 0.98 | 离线子进程退出 0 |
| `test_release_prelaunch_scope.py` | pass_offline | 0.285 | 离线子进程退出 0 |
| `test_release_review_workflow.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_research_backend_identity.py` | pass_offline | 0.404 | 离线子进程退出 0 |
| `test_research_feed_status.py` | pass_offline | 0.24 | 离线子进程退出 0 |
| `test_runtime_ops.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_scan_context_m31.py` | pass_offline | 0.781 | 离线子进程退出 0 |
| `test_scan_dispatch_boundary.py` | legacy_fail | 0.04 | ModuleNotFoundError: No module named 'test_scanner' |
| `test_scan_event_alignment.py` | pass_offline | 0.04 | 离线子进程退出 0 |
| `test_scan_event_extraction.py` | legacy_fail | 0.342 | ModuleNotFoundError: No module named 'm35_fixture' |
| `test_scan_event_facts.py` | pass_offline | 0.349 | 离线子进程退出 0 |
| `test_scan_event_protocol_m38.py` | legacy_fail | 0.351 | ModuleNotFoundError: No module named 'test_scan_event_facts' |
| `test_scan_evidence_m30.py` | pass_offline | 0.941 | 离线子进程退出 0 |
| `test_scan_joint_m29.py` | external_dep | 0.125 | 含外部 Work 路径；离线子进程退出 0 |
| `test_scan_transport_p55.py` | external_dep | 1.059 | 依赖本机 HTTP 服务端口绑定；沙箱 PermissionError: Operation not permitted；沙箱外复测授权请求失败，未证实旧接口失效 |
| `test_scanner.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_scheduled_freeze_p54.py` | pass_offline | 8.477 | 离线子进程退出 0 |
| `test_security_status_p85.py` | legacy_fail | 1.476 | ValueError: 请先确认样本的交易所当地历史截止时间；FAILED (errors=1) |
| `test_selected_confirmation_diagnostic.py` | pass_offline | 0.562 | 离线子进程退出 0 |
| `test_separate_price_units.py` | pass_offline | 0.931 | 离线子进程退出 0 |
| `test_shadow_entry_p50.py` | pass_offline | 4.239 | 离线子进程退出 0 |
| `test_shadow_events_m35.py` | legacy_fail | 0.397 | ModuleNotFoundError: No module named 'test_workflow_fixes' |
| `test_shadow_input_v2.py` | legacy_fail | 0.076 | ModuleNotFoundError: No module named 'test_shadow_scans' |
| `test_shadow_scans.py` | legacy_fail | 0.075 | ModuleNotFoundError: No module named 'test_workflow_fixes' |
| `test_sina_receipt_p73.py` | pass_offline | 6.834 | 离线子进程退出 0 |
| `test_source_receipts_m32.py` | pass_offline | 0.506 | 离线子进程退出 0 |
| `test_source_tags.py` | pass_offline | 0.676 | 离线子进程退出 0 |
| `test_squeeze_launch_consistency.py` | pass_offline | 0.238 | 离线子进程退出 0 |
| `test_standard_required_conditions.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |
| `test_stock_profiles.py` | pass_offline | 1.63 | 离线子进程退出 0 |
| `test_stock_trades.py` | pass_offline | 0.234 | 离线子进程退出 0 |
| `test_structure_length_independence.py` | pass_offline | 0.242 | 离线子进程退出 0 |
| `test_system_proxy.py` | pass_offline | 0.239 | 离线子进程退出 0 |
| `test_ttp_assessment.py` | legacy_fail | 0.038 | ModuleNotFoundError: No module named 'test_holding_research' |
| `test_two_layer_scan.py` | pass_offline | 2.046 | 离线子进程退出 0 |
| `test_video_acquisition_p76.py` | legacy_fail | 0.24 | ModuleNotFoundError: No module named 'test_chartplayers_bridge_p51' |
| `test_video_completed_import.py` | pass_offline | 0.183 | 离线子进程退出 0 |
| `test_video_context.py` | pass_offline | 0.449 | 离线子进程退出 0 |
| `test_video_contract.py` | pass_offline | 0.399 | 离线子进程退出 0 |
| `test_video_gt_workflow_p86.py` | external_dep | 0.949 | 依赖仓库外 /Users/stone/Code/local-llm-benchmark/scripts/video_evidence；FAIL: test_page_pending_and_decision_frame_context (__main__.Workflow.test_page_pending_and_decision_frame_context)；AssertionError: 404 != 200；FAILED (failures=2, errors=11) |
| `test_video_input_revisions.py` | pass_offline | 0.34 | 离线子进程退出 0 |
| `test_video_model.py` | legacy_fail | 0.77 | FAIL: test_worker_saves_effective_mode_receipt_without_changing_quality_flags (__main__.VideoModelTests.test_worker_saves_effective_mode_receipt_without_changing_quality_flags)；AssertionError: Expected 'post' to have been called once. Called 0 times.；FAILED (failures=13, errors=1) |
| `test_video_module_removed.py` | pass_offline | 0.73 | 离线子进程退出 0 |
| `test_video_research.py` | pass_offline | 0.404 | 离线子进程退出 0 |
| `test_video_stream.py` | external_dep | 0.392 | 依赖本机 HTTP 服务端口绑定；沙箱 PermissionError: Operation not permitted；沙箱外复测授权请求失败，未证实旧接口失效 |
| `test_video_support_review_m56.py` | pass_offline | 0.403 | 离线子进程退出 0 |
| `test_vision_scan.py` | legacy_fail | 0.239 | pydantic_core._pydantic_core.ValidationError: 1 validation error for AnalysisResult；pydantic_core._pydantic_core.ValidationError: 1 validation error for AnalysisResult；FAILED (errors=2) |
| `test_visual_jobs_p71.py` | legacy_fail | 2.169 | FAIL: test_exact_refresh_task_avoids_repeated_submissions_and_failure_backoff (__main__.VisualTests.test_exact_refresh_task_avoids_repeated_submissions_and_failure_backoff)；AssertionError: 0 != 1；FAILED (failures=1, errors=14) |
| `test_workflow_fixes.py` | core_suite | 整套 | 原入口 20 套整套实跑通过 |

## 扩展入口

`venv/bin/python scripts/test_extended.py` 精选 **23 套**合成回归，具体固定名单见入口 `SUITES`。每套 30 秒上限、整个入口 59 秒预算，非零退出立即失败；两次完整连续实跑均为 23/23，通过耗时 **19.10 秒、18.65 秒**（包含进程启动与清理）。这些数字是本机实测，不代表任意机器的性能保证。

已静态检查选中测试不含 `/Users/stone/Documents/Work` 或 `data/zqtrade.db`；未收录 fixture 空模块、旧 CSV 正确率入口、外部证据回放、端口服务测试及旧兄弟模块导入失败项。测试结束临时数据库与字体缓存自动清理。

## scripts/ 全部顶层脚本

下表涵盖当前全部 32 个顶层 `.py` 文件（含新增扩展入口）。`v3_benchmark/**` 非顶层且受保护，原地完整保留。引用扫描覆盖 `core/ web/ scripts/ tests/ docs/ openspec/ scheduler/ .github/`（含隐藏与忽略文件）及仓库根文档、启动文件和两份 release。先做文件名及去扩展名的保守字符串扫描，再用精确文件名与 Python 导入形式列出引用；字节码、文件自身及本次新增的盘点/归档说明不构成迁移依据。历史路线图的引用同样算有效引用。

- release A：`/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT存疑逐例复核/release.json`
- release B：`/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT联合整理结构/第四阶段/structure-verify-confirmed-history-before-reranking/release.json`

| 脚本 | 功能简述 | 引用文件（无表示未检出，不代表应删除） | 处置建议 |
|---|---|---|---|
| `analyze.py` | 六维打分开仓分析工具 - CLI入口 | 未检出 | 保留（受任务保护） |
| `apply_gt_context_audit.py` | Validate by default; --apply installs metadata after an SQLite backup. | 未检出 | 保留（受任务保护） |
| `audit_gt_library.py` | Build a read-only, dimension-level ZQ-Trade GT quality ledger. | `scripts/score_gt_regressions.py`、`tests/test_gt_regression_scoring.py` | 保留（受任务保护） |
| `audit_scan_context_m31.py` | Real queued scope/backend/freeze/save/API using saved OHLCV; no model inference. | `docs/REFACTORING_PLAN.md` | 保留（历史文档有引用） |
| `audit_source_time_m32.py` | Real HTTP -> actual backend -> frozen receipt -> isolated queued save/API. No model. | `docs/REFACTORING_PLAN.md` | 保留（历史文档有引用） |
| `backup.py` | Verified local snapshots and restore into a new, empty data directory. | `tests/test_release_review_workflow.py`、`tests/test_scanner.py`、`tests/test_foundation.py`、`docs/REFACTORING_PLAN.md`、`README.md` | 保留（受任务保护） |
| `batch_analyze.py` | 批量分析指定股票并生成图表到 charts/test/ | `tests/test_analysis_entry_directions.py` | 保留（测试/代码直接引用） |
| `batch_charts.py` | 旧CSV批量重算入口已停用；历史显示图必须用冻结输入和已存ScoreCard恢复。 | `tests/test_analysis_entry_directions.py` | 保留（测试/代码直接引用） |
| `batch_compare.py` | 批量对比脚本：人工标注 vs 算法输出 | `tests/test_analysis_entry_directions.py` | 保留（测试/代码直接引用） |
| `capture_stock_trades.py` | Public bounded capture; no production writes or credentials. | `docs/stock-trade-source-contract.md` | 保留（来源契约文档引用） |
| `cleanup_runtime.py` | Conservative runtime garbage collection. Reporting is the default. | `tests/test_runtime_ops.py`、`docs/REFACTORING_PLAN.md` | 保留（受任务保护） |
| `fix_detail.py` | Apply all stock_detail.html changes atomically. | `docs/REFACTORING_PLAN.md` | 保留（历史文档有引用） |
| `gt_rating_173.py` | Default GT rating release, after 180-case raw market acceptance. | `web/services/gt_rating_basis_worker.py`、`docs/REFACTORING_PLAN.md`、`release A`、`release B` | 保留（受任务保护） |
| `gt_rating_dn.py` | Current six-dimension rating for frozen hourly inputs. | `web/services/gt_rating_basis_worker.py`、`web/services/gt_rating.py`、`docs/REFACTORING_PLAN.md`、`openspec/changes/unify-gt-structure-rating/design.md` | 保留（受任务保护） |
| `gt_rating_lk.py` | Default GT LK release entry for frozen hourly market inputs. | `web/routes/gt_holdout.py`、`web/services/gt_rating_basis_worker.py`、`docs/REFACTORING_PLAN.md`、`release A`、`release B` | 保留（受任务保护） |
| `gt_rating_pt.py` | Default GT PT release and the standard market-only entry point. | `docs/REFACTORING_PLAN.md`、`release A`、`release B` | 保留（受任务保护） |
| `gt_rating_sf.py` | Default GT SF release for frozen hourly inputs. | `web/routes/gt_holdout.py`、`web/services/gt_rating_basis_worker.py`、`docs/REFACTORING_PLAN.md`、`release A`、`release B` | 保留（受任务保护） |
| `gt_rating_ty.py` | Default GT TY release for frozen hourly inputs. | `web/routes/gt_holdout.py`、`web/services/gt_rating_basis_worker.py`、`docs/REFACTORING_PLAN.md` | 保留（受任务保护） |
| `import_indices.py` | 批量导入指数成分股到品种库 | 未检出 | 保留（受任务保护） |
| `import_weekly_gt_samples.py` | Explicit offline GT import. Back up the database before a production run. | 未检出 | 保留（受任务保护） |
| `publish_gt_scope.py` | Publish GT review scope for the detail API and browser from one read-only snapshot. | 未检出 | 保留（受任务保护） |
| `refresh_instrument_names.py` | Explicitly fill missing display names; does not fetch K-lines or run analysis. | 未检出 | 保留（受任务保护） |
| `repair_analysis_charts.py` | Restore legacy display charts from frozen rules; default is a read-only audit. | `scripts/batch_charts.py` | 保留（受任务保护） |
| `replay_gt_calibration.py` | Offline, versioned CN/US chart replay; never writes human labels or production stocks. | `tests/test_calibration_source_scope.py`、`tests/test_gt_replay_inputs.py` | 保留（受任务保护） |
| `replay_gt_rule_version.py` | Run one installed rule version on a saved GT snapshot in an isolated process. | 未检出 | 保留（受任务保护） |
| `score_gt_regressions.py` | Review archived judgments against a frozen GT ledger without running inference. | `tests/test_gt_regression_scoring.py` | 保留（受任务保护） |
| `serve.py` | 一键启动 ZQ-Trade 标注系统 | `web/app.py`、`scripts/service_ctl.py`、`tests/test_runtime_ops.py`、`tests/test_foundation.py`、`docs/REFACTORING_PLAN.md`、`README.md`、`start.sh` | 保留（受任务保护） |
| `service_ctl.py` | Read-only diagnostics and explicit, graceful local service restart. | `tests/test_runtime_ops.py` | 保留（受任务保护） |
| `test.py` | Run application suites in separate processes and temporary data directories, offline. | `tests/test_regression.py`、`docs/REFACTORING_PLAN.md`、`.github/workflows/application-tests.yml`、`README.md`、`AGENTS.md`、`release A`、`release B` | 保留（受任务保护） |
| `test_extended.py` | Run fast synthetic regression suites in isolated, offline subprocesses. | `README.md` | 保留（受任务保护） |
| `version_score_v3.py` | Run the V3 worker against one saved frozen input. | `web/services/gt_rule_versions.py` | 保留（受任务保护） |
| `video_navigation_acceptance.py` | Durable full-app navigation fixture, no lifespan/workers or remote requests. | 未检出 | 保留（受任务保护） |

本次确认可迁移的废弃一次性脚本为 **0 个**。`fix_detail.py`、M31/M32 审计脚本均被 `docs/REFACTORING_PLAN.md:36` 提及，`batch_compare.py` 等被 `tests/test_analysis_entry_directions.py` 导入；不删除引用、不迁移有引用的脚本。`scripts/legacy/README.md` 记录空归档清单及原用途。

## 验收与数据保护

- `venv/bin/python scripts/test.py`：20 套全部通过。
- `venv/bin/python scripts/test_extended.py`：连续两遍 23 套全部通过，19.10 秒 / 18.65 秒。
- `openspec validate --all --strict`：3 项通过，0 失败。
- release B 的 523 个仓库文件：仅已知 `web/config.py`、`web/services/gt_holdout.py` 两处与锁定值不同；新增差异 0。release A 的 522 个仓库文件也仅有相同两处既存差异。只读检查两份 release.json，不修改其任何锁定文件。
- 结束时测试源码及两份 release.json 的 SHA256 与开始基线相同。生产数据库哈希在多次采样间持续变化，`logs/application.log` 同期记录现有服务每 15 秒发送机会提醒、每分钟分层扫描；因此不能宣称生产库文件哈希不变，也不单凭此归因全部变化。本任务没有主动回写或恢复生产库，未停止现有服务。此次只修改 README、新入口与盘点/归档说明；没有服务代码变更，无需重启 8000。

## 复核方法

分类不是全仓测试通过声明：旧测试中的错误不会因本任务改写。逐文件错误摘要保留在上表。完整测试输出仅作为 `/tmp` 临时验证产物，不纳入 Git。可按上述隔离环境和断网 bootstrap 重跑任意文件；无 main 的测试需在 runpy 返回后将命名空间装入 ModuleType，以 `unittest.defaultTestLoader.loadTestsFromModule` 执行并检查 `wasSuccessful()`。脚本引用可使用 `rg --hidden --no-ignore -a -F` 对完整文件名和去扩展名分别扫描所有规定目录及两份 release，排除文件自身后人工核对；不得仅凭零 CLI 调用次数判为废弃。
