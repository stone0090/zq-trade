# 历史脚本归档

本次实际迁移列表：空（0 个）。

迁移仅限全仓代码、文档、测试及两份指定 release.json 均无引用的废弃一次性脚本。检查在新增盘点文档之前进行；文件自身和字节码缓存不构成代码/文档引用。

| 候选脚本 | 原用途 | 本次处置依据 |
|---|---|---|
| fix_detail.py | Windows 路径下的详情页一次性文本修补 | docs/REFACTORING_PLAN.md 有明确引用，原地保留 |
| audit_scan_context_m31.py | M31 冻结行情扫描范围审计 | docs/REFACTORING_PLAN.md 有明确引用，原地保留 |
| audit_source_time_m32.py | M32 行情来源时间审计 | docs/REFACTORING_PLAN.md 有明确引用，原地保留 |
| batch_compare.py | 已停用的旧 CSV 对比入口及长向诊断函数 | tests/test_analysis_entry_directions.py 直接导入，原地保留 |
| batch_analyze.py / batch_charts.py | 旧批量分析与绘图入口 | tests/test_analysis_entry_directions.py 直接导入，原地保留 |

受保护脚本即使零引用也继续保留；没有为凑归档数量移动仍被引用或用途未证实废弃的脚本。完整检查口径及全部顶层脚本见 [盘点文档](../../docs/TEST_AND_SCRIPT_INVENTORY.md)。
