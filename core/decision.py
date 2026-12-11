"""Versioned policies: required-C veto and preserved legacy policy replay.

Grade thresholds stay unchanged; source and evidence guards qualify new decisions.
No web dependency and no implicit conversion of research evidence into GT.
"""
from core.types import ScoreCard, GradeScore, ReleaseLevel
from core.serializer import scorecard_to_dict, extract_grades

STRATEGY_VERSION = 'decision-contract-v3'
STANDARD_ANALYSIS_VERSION = 'standard-platform-spacing-v13'
RISK_REVIEW_REASON = '旧半风险补偿规则缺少来源支持；完整条件与分批风险需人工核验'
GRADE_ORDER = {'S':4,'A':3,'B':2,'C':1,'待定':0,None:-1,'':-1}


def resolve_analysis_direction(result):
    """Read explicit result/card declarations; absent or conflicting is unknown.

    Legacy cards may serialize an empty direction. That is not a declaration,
    and cannot create a long side when the result also has no declared side.
    An explicitly unresolved result direction is never filled from its card.
    """
    declared = [result['direction']] if 'direction' in result else []
    card = result.get('score_card') or {}
    if not isinstance(card, dict):
        return 'unknown'
    metadata = card.get('analysis_metadata') or {}
    if not isinstance(metadata, dict):
        return 'unknown'
    for value in (card.get('analysis_direction'), metadata.get('direction')):
        if value not in (None, ''):
            declared.append(value)
    if not declared or any(value not in ('long', 'short') for value in declared):
        return 'unknown'
    return declared[0] if all(value == declared[0] for value in declared) else 'unknown'


def grade_at_least(grade, threshold):
    return GRADE_ORDER.get(grade,-1) >= GRADE_ORDER.get(threshold,-1)


def alert_eligibility(grades):
    watching = (grades.get('dl_grade') == 'S'
                and all(grade_at_least(grades.get(d),'B') for d in ('pt_grade','lk_grade'))
                and grades.get('sf_grade') in ('1st','2nd'))
    focused = (grades.get('dl_grade') == 'S'
               and all(grade_at_least(grades.get(d),'A') for d in ('pt_grade','lk_grade','ty_grade'))
               and grades.get('sf_grade') == '1st')
    trade = focused and grade_at_least(grades.get('dn_grade'),'A')
    return {'watching':watching,'focused':focused,'trade':trade}


def required_condition_status(grades):
    """Only explicit C is a confirmed veto; unknown/pending is never satisfied.

    SF is a numerical category, not a C grade; phase evidence is checked separately.
    """
    failed = [dim.upper() for dim in ('dl','pt','lk','ty','dn')
              if grades.get(dim+'_grade') == 'C']
    unknown = [dim.upper() for dim in ('dl','pt','lk','ty','dn')
               if grades.get(dim+'_grade') not in ('S','A','B','C')]
    if grades.get('sf_grade') not in ('1st','2nd','3rd'):
        unknown.append('SF')
    return failed, unknown


def standard_analysis_position(card: ScoreCard):
    serialized = scorecard_to_dict(card)
    grades = extract_grades(serialized)
    failed, unknown = required_condition_status(grades)
    if failed:
        return '不做', '标准模式必要条件不满足：' + '、'.join(dim+'=C' for dim in failed)
    from core.platform_evidence import platform_recovery_review, PLATFORM_PENDING_REASON
    platform_review = platform_recovery_review(serialized, grades.get('pt_grade'))
    from core.release_evidence import release_position_override
    override, review = release_position_override(serialized, grades.get('sf_grade'))
    if override and (grades.get('sf_grade') == '3rd' or review['reset_required'] or review['status'] == 'rejected'):
        return override
    if unknown:
        return '等待', '标准模式条件尚未确定：' + '、'.join(unknown)
    if platform_review['required']:
        return '等待', PLATFORM_PENDING_REASON
    if override:
        return override
    from core.entry_timing import entry_timing_review
    timing = entry_timing_review(serialized)
    if timing['status'] != 'within_code_episode_bounds':
        return ('不做' if timing['status'] == 'expired' else '等待'), timing['reason']
    position, reason = legacy_analysis_position(card)
    if position == '0.5R':
        return '等待', RISK_REVIEW_REASON
    if position == '1R':
        return position, '现有工程筛选：DL=S、PT/LK/TY/DN≥A、SF=1st；交易计划仍需核验'
    return position, reason


def decision_for_result(result, *, historical=False):
    """Create an application decision from algorithm evidence, never human labels.

    Fresh standard results always receive the current required-condition veto,
    regardless of backend or supplied version. Only read-only historical replay
    can retain an old recommendation. Alert qualification remains a separate
    policy, not inferred from a position.
    """
    grades = dict(result.get('grades') or {})
    card = result.get('score_card') or {}
    mode = result.get('mode', 'standard')
    eligibility = alert_eligibility(grades)
    if mode != 'standard':
        eligibility = dict(watching=False, focused=False, trade=False)
    kind = 'trade' if eligibility['trade'] else ('candidate' if eligibility['watching'] or eligibility['focused'] else 'none')
    failures = []
    if grades.get('dl_grade') != 'S':
        failures.append('DL未达到S')
    for dim in ('pt','lk','ty','dn'):
        if not grade_at_least(grades.get(dim+'_grade'),'A'):
            failures.append(dim.upper()+'未达到A')
    if grades.get('sf_grade') != '1st':
        failures.append('SF不是1st')
    if mode != 'standard':
        failures = ['该模式尚未实现提醒规则，需人工复核']
    analysis_version = (STANDARD_ANALYSIS_VERSION if mode == 'standard' and not historical
                        else card.get('analysis_strategy_version') or 'legacy-analysis-position-v1')
    analysis = {'strategy_version':analysis_version if result.get('engine','rules') == 'rules' else 'backend-recommendation-v1',
                'recommendation':result.get('position_size') or '',
                'reason':card.get('position_reason') or '',
                'source':result.get('engine','rules')}
    if mode == 'standard' and analysis_version == STANDARD_ANALYSIS_VERSION:
        analysis['qualification_policy_version'] = STANDARD_ANALYSIS_VERSION
        analysis['evidence_refs'] = ['ZSQ-TY-20260502']
        failed, unknown = required_condition_status(grades)
        if failed:
            analysis.update(recommendation='不做',reason='标准模式必要条件不满足：'+'、'.join(dim+'=C' for dim in failed))
        elif unknown and analysis['recommendation'] in ('1R','0.5R'):
            analysis.update(recommendation='等待',reason='标准模式条件尚未确定：'+'、'.join(unknown))
        from core.release_evidence import release_position_override
        override, review = release_position_override(card, grades.get('sf_grade'))
        analysis['release_review'] = review
        if not failed and override and (not unknown or grades.get('sf_grade') == '3rd' or review['reset_required'] or review['status'] == 'rejected'):
            analysis.update(recommendation=override[0], reason=override[1])
        if review['required'] and review['status'] != 'verified':
            eligibility.update(watching=False, focused=False, trade=False)
            kind = 'none'
            failures.append('释放阶段证据待人工复核')
    if mode == 'standard' and not historical:
        from core.platform_evidence import platform_recovery_review, PLATFORM_PENDING_REASON
        platform_review = platform_recovery_review(card, grades.get('pt_grade'))
        analysis['platform_review'] = platform_review
        if platform_review['required']:
            eligibility['trade'] = False
            kind = 'candidate' if eligibility['watching'] or eligibility['focused'] else 'none'
            failures.append(PLATFORM_PENDING_REASON)
            if analysis['recommendation'] != '不做':
                analysis.update(recommendation='等待', reason='；'.join(filter(None, [analysis['reason'], PLATFORM_PENDING_REASON])))
    if mode == 'standard' and not historical and analysis['recommendation'] in ('1R','0.5R'):
        if analysis['recommendation'] == '0.5R' or not eligibility['trade']:
            analysis.update(recommendation='等待', reason=RISK_REVIEW_REASON)
        analysis['risk_execution_status'] = 'separate_plan_required'
    if card.get('joint_judgement') is not None:
        # M29/M30 is a research evidence ledger, never an alert qualification.
        eligibility['trade'] = False
        kind = 'candidate' if eligibility['watching'] or eligibility['focused'] else 'none'
        failures.append('模型与代码融合尚未通过独立效果验收')
        if analysis['recommendation']!='不做':
            analysis.update(recommendation='等待', reason='；'.join(filter(None,[analysis['reason'],'模型与代码融合结果仅供复核'])))
    direction = resolve_analysis_direction(result)
    card_direction = card.get('analysis_direction')
    momentum = card.get('dn_result') or {}
    expected_momentum = {'long':'bullish','short':'bearish'}.get(direction)
    reverse_momentum = bool(momentum.get('direction') in ('bullish','bearish')
                            and momentum['direction'] != expected_momentum)
    measured_short = (direction == 'short' and card_direction == 'short'
                      and card.get('analysis_strategy_version') == STANDARD_ANALYSIS_VERSION
                      and card.get('component_evaluation_policy') == 'independent-available-components-v1'
                      and momentum.get('direction') == 'bearish' and momentum.get('trigger_idx', -1) >= 0)
    if mode == 'standard' and (direction not in ('long','short')
                               or card_direction not in (None, '', direction)
                               or reverse_momentum or (direction == 'short' and not measured_short)):
        reason = 'DN方向尚未确认、与分析方向冲突，或缺少对应方向的完整分析'
        eligibility.update(watching=False, focused=False, trade=False)
        kind = 'none'
        failures.append(reason)
        analysis['direction_review'] = {'status':'unsupported_or_conflicting',
            'requested_direction':result.get('direction'), 'resolved_direction':direction,
            'score_card_direction':card_direction,
            'reverse_momentum':reverse_momentum,
            'automatic_direction_recognition':card.get('direction_resolution',{}).get('version') == 'observed-DN-direction-v1'}
        # Reading an old record never rewrites its original recommendation.
        if not historical and analysis['recommendation'] != '不做':
            analysis.update(recommendation='等待',
                            reason='；'.join(filter(None, [analysis['reason'], reason])))
    source = card.get('input_evidence') or {}
    if mode == 'standard':
        from core.entry_timing import entry_timing_review
        timing = entry_timing_review(card)
        analysis['entry_timing_review'] = timing
        if timing['status'] != 'within_code_episode_bounds':
            eligibility['trade'] = False
            kind = 'candidate' if eligibility['watching'] or eligibility['focused'] else 'none'
            failures.append(timing['reason'])
            if not historical and analysis['recommendation'] != '不做':
                analysis.update(recommendation='不做' if timing['status'] == 'expired' else '等待',
                                reason='；'.join(filter(None, [analysis['reason'], timing['reason']])))
    platform_result = card.get('pt_result')
    test_policy = (platform_result.get('test_event_policy', 'legacy_points')
                   if isinstance(platform_result, dict) else 'legacy_points')
    evidence = {'data_time':result.get('last_data_time') or card.get('data_end'),
                'input_sha256':source.get('sha256'),
                'has_frozen_ohlcv':bool(source.get('dataset')),
                'dimensions':{dim:card.get(dim+'_result') for dim in ('dl','pt','lk','sf','ty','dn')},
                'platform_tests':{'representation':test_policy,
                    'verification_status':'full_adjustment_semantics_not_verified',
                    'note':'几何离开和返回去重不等同于已验证完整调整；意图模式须使用独立策略。'}}
    return {'schema_version':1,'strategy_version':STRATEGY_VERSION,
            'verification_status':('standard_release_evidence_guard_active_other_rules_pending' if analysis_version == STANDARD_ANALYSIS_VERSION else 'legacy_pending_course_verification'),
            'mode':mode,'grades':grades,'analysis':analysis,
            'alert':{'strategy_version':'source-qualified-alert-v2','classification':kind,
                     'eligible':eligibility['trade'],'eligibility':eligibility,
                     'unmet_conditions':failures,
                     'reason':'达到现有交易提醒条件' if kind == 'trade' else '；'.join(failures)},
            'policy_difference':analysis['recommendation'] in ('1R','0.5R') and kind != 'trade',
            'evidence':evidence}


def legacy_analysis_position(card: ScoreCard):
    """
    历史策略重放；以下规则仅描述旧实现，不能授予当前入场或半风险资格。

    规则:
    - DN 待定 → 等待
    - SF=3rd → 不做（动能已消耗完）
    - 所有维度均≥A（SF=1st视为≥A） → 1R
    - TY≥A + DN≥S → 0.5R（即使PT/LK/SF不够好）
    - SF=2nd + 其他一般 → 等待
    - 其余 → 不做
    """
    # DN pending → 等待
    if card.dn_result and card.dn_result.pending:
        return "等待", "DN尚未触发，等待突破K线出现"

    # LK/SF pending → 等待
    if card.lk_result and card.lk_result.pending:
        return "等待", "LK待定（结构/平台条件不足）"
    if card.sf_result and card.sf_result.pending:
        return "等待", "SF待定（等待LK确定后评估）"

    # SF=3rd → 不做
    if card.sf_result and not card.sf_result.pending and card.sf_result.score == ReleaseLevel.THIRD:
        return "不做", f"SF=3rd，动能已消耗完，需等待全新独立结构"

    # DL未通过 → 等待观察
    if card.dl_result and not card.dl_result.passed:
        return "等待", f"DL未成熟({card.dl_result.kline_count}根)，继续观察"

    # TY=pending → 等待
    if card.ty_result and card.ty_result.pending:
        return "等待", "TY尚未形成，挤压不足，继续观察"

    # 收集除DL外各维度不达A的原因（DL只有S/C，已在上面处理）
    shortfalls = []

    pt = card.pt_result
    if pt:
        # 用激活平台的评分（PT整体score在DN激活后更新）
        if pt.score.value < GradeScore.A.value:
            shortfalls.append(f"PT={pt.score}")
    else:
        shortfalls.append("PT=?")

    lk = card.lk_result
    if not lk or lk.pending or lk.score.value < GradeScore.A.value:
        if lk and lk.pending:
            shortfalls.append("LK=待定")
        else:
            shortfalls.append(f"LK={lk.score}" if lk else "LK=?")

    sf = card.sf_result
    if sf and sf.pending:
        shortfalls.append("SF=待定")
    else:
        sf_is_1st = sf and sf.score == ReleaseLevel.FIRST
        if not sf_is_1st:
            shortfalls.append(f"SF={sf.score}" if sf else "SF=?")

    ty = card.ty_result
    if not ty or ty.pending or ty.score.value < GradeScore.A.value:
        shortfalls.append(f"TY={'待定' if (ty and ty.pending) else (ty.score if ty else '?')}")

    dn = card.dn_result
    if not dn or dn.score.value < GradeScore.A.value:
        shortfalls.append(f"DN={dn.score}" if dn else "DN=?")

    # 1R: 所有维度均≥A（SF=1st算≥A）
    if not shortfalls:
        return "1R", "所有维度均≥A，标准仓位"

    # 0.5R: TY≥A + DN≥S，即使PT/LK/SF不够好也可半仓
    ty_good = ty and ty.score.value >= GradeScore.A.value
    dn_great = dn and dn.score == GradeScore.S
    if ty_good and dn_great:
        return "0.5R", f"TY≥A+DN=S，可半仓做（{', '.join(shortfalls)}）"

    # SF=2nd + 其他维度一般 → 等待
    if sf and not sf.pending and sf.score == ReleaseLevel.SECOND:
        return "等待", f"SF=2nd，需再等一段调整（{', '.join(shortfalls)}）"

    # 其余情况 → 不做
    return "不做", f"条件不足（{', '.join(shortfalls)}）"
