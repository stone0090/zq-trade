平台恢复资格闸门（P10）
======================

只对新标准分析中实际激活的 PT 侧生效。`pt_result.platform_type`
决定读取 resistance 或 support 侧；该侧存在实体穿越、恢复测试计数，
并且 PT 获得 S/A/B 时，认定现有恢复分支需要核验。
未穿越或只有未激活侧穿越，不扩展本闸门。

`decision.analysis.platform_review` 契约：

- policy_version：standard-platform-recovery-pending-v1。
- required：是否涉及上述恢复分支。
- status：pending 或 not_required；当前没有 verified 输入捷径。
- active_side、body_penetrations、legacy_post_pen_tests：保留算法观察。
- input_sha256：已有冻结输入标识；缺失时为 null，不声称来源已核验。
- independent_events_status、recovery_rule_status：unverified 或 not_applicable。
- manual_review_required、issues：复核状态与原因。

涉及恢复时，评分不改成 C，计数和冻结来源不改动；交易资格为 false，
既有候选条件成立时保留 candidate，分析建议为“等待”。明确 C 否决或
已有明确“不做”不被提升。释放证据闸门同时保留，任一待核验条件都不能
通过交易资格。只读 historical=True 回放不应用新闸门，不重写历史 GT。

入口是 core 标准仓位评估与应用 AnalysisResult 边界；扫描分类再次计算
decision；详情显示保存的当前分析 decision；提醒发送前对冻结结果重新
计算资格，因此升级前排队的恢复提醒也会 blocked，且不调用通知器。
不重写旧机会的原始发现证据。

后续人工核验需要专用、版本化、绑定输入哈希的事件与适用规则证据。
来源未确认“固定两次恢复”，本批不提供勾选 verified 绕过待证规则的 API。
未实现意图识别、独立事件算法或第三次调整时序修正。
