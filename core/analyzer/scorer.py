"""
综合评分引擎

编排6个维度的分析流程，六维结果直接展示，不做加权打分；开仓建议另经必要条件和证据守卫。
概念顺序: PT → DL → LK → SF → TY → DN（PT反推DL边界）
实现顺序: 粗算DL → PT → 修正DL → LK → TY → DN → SF（固定启动前区间）
"""
import pandas as pd
from copy import deepcopy
from datetime import datetime

from core.types import (
    AnalyzerConfig, ScoreCard, GradeScore, ReleaseLevel,
    ContourResult, ReleaseResult, SqueezeResult, MomentumResult
)
from core.analyzer.structure import analyze_structure
from core.analyzer.platform import analyze_platform, activate_platform, _set_active
from core.analyzer.contour import analyze_contour
from core.analyzer.squeeze import analyze_squeeze, qualify_squeeze_after_launch
from core.analyzer.momentum import analyze_momentum
from core.analyzer.release import analyze_release
from core.utils.helpers import clean_ohlcv


def validate_analysis_direction(direction: str) -> None:
    """Auto direction comes from an observed DN, never the chart's trend."""
    if direction not in ('long', 'short', 'auto'):
        raise ValueError('分析方向须为long、short或auto')


def run_full_analysis(df: pd.DataFrame,
                      symbol: str = "",
                      config: AnalyzerConfig = None,
                      market: str = 'cn', *, direction: str = 'long') -> ScoreCard:
    """
    运行完整的六维分析流程。

    概念顺序: PT → DL → LK → SF → TY → DN（PT反推DL边界）
    实现顺序: 粗算DL → PT → 修正DL → LK → TY → DN → SF（固定启动前区间）
    auto先检测双向DN，再按实际DN选择阻力/支撑和后续评估方向。
    没有观察到DN时方向保持unknown，不以平台优劣或整图趋势猜方向。
    DL < 90根时继续分析后续维度，但标注"结构未成熟"。
    """
    validate_analysis_direction(direction)
    if config is None:
        config = AnalyzerConfig()

    # Analysis consumes OHLCV; detach provenance before repeated pandas slices.
    # Keep the caller frame and its evidence metadata intact.
    df = df.copy(deep=False)
    df.attrs = {}
    # 数据清洗
    df = clean_ohlcv(df)

    card = ScoreCard()
    card.symbol = symbol
    card.market = market
    card.analysis_direction = direction
    card.analysis_time = datetime.now()
    card.total_klines = len(df)

    if len(df) > 0:
        card.data_start = df.index[0]
        card.data_end = df.index[-1]

    dl = analyze_structure(df, config)
    if direction == 'auto':
        probe_dl = deepcopy(dl)
        pt = analyze_platform(df, probe_dl, config, market=market, entry_direction='auto',
                              candidate_levels=probe_dl.boundary_evidence.get('candidate_levels'))
        _refine_dl_from_pt(probe_dl, pt, config, df=df)
        ty = analyze_squeeze(df, probe_dl, config, platform=pt, direction=None)
        dn = analyze_momentum(df, probe_dl, pt, ty, config, direction=None)
        side = {'bullish':'long', 'bearish':'short'}.get(dn.direction, 'unknown')
        card.analysis_direction = side
        card.direction_resolution = dict(version='observed-DN-direction-v1',
            requested='auto', status='observed' if side != 'unknown' else 'not_observed',
            direction=side, probe_trigger_idx=dn.trigger_idx)
    from core.analyzer.structure_cycles import recover_price_cycles
    recovered = recover_price_cycles(df, dl, market=market,
                                     direction=card.analysis_direction, config=config)
    if recovered is not dl:
        dl = recovered
        if direction == 'auto':
            probe_dl = deepcopy(dl)
            pt = analyze_platform(df, probe_dl, config, market=market, entry_direction='auto',
                              candidate_levels=probe_dl.boundary_evidence.get('candidate_levels'))
            ty = analyze_squeeze(df, probe_dl, config, platform=pt, direction=None)
            dn = analyze_momentum(df, probe_dl, pt, ty, config, direction=None)
            side = {'bullish':'long', 'bearish':'short'}.get(dn.direction, 'unknown')
            card.analysis_direction = side
            card.direction_resolution.update(direction=side,
                status='observed' if side != 'unknown' else 'not_observed',
                probe_trigger_idx=dn.trigger_idx)
    return _analyze_selected_structure(df, card, dl, config)


def _analyze_selected_structure(df, card, dl, config, *, refine_dl=True, finalize=True):
    """Shared component pipeline; explicit diagnostics keep the supplied scope."""
    card.component_evaluation_policy = 'independent-available-components-v1'
    # ─── 1. DL 独立结构 ───
    card.dl_result = dl

    # DL < 90根时不终止，继续分析但标注
    if dl.kline_count == 0:
        # 完全没有检测到结构
        card.early_terminated = True
        card.early_terminate_reason = "未检测到盘整结构，后续维度无法分析"
        if finalize:
            _finalize_card(card)
        return card

    # ─── 2. PT 平台位 ───
    side = {'long':'bullish', 'short':'bearish'}.get(card.analysis_direction)
    pt = analyze_platform(df, dl, config, market=card.market,
                          entry_direction=side or 'auto',
                          candidate_levels=dl.boundary_evidence.get('candidate_levels'))
    if side:
        _set_active(pt, 'resistance' if side == 'bullish' else 'support')
    elif dl.boundary_evidence.get('candidate_levels'):
        _set_active(pt, dl.boundary_evidence['side'])
    card.pt_result = pt

    # ─── 2b. PT→DL边界修正 ───
    # 如果PT的第一个触碰点远在DL起点之后，收紧DL边界
    if refine_dl:
        measured_start = dl.structure_start_idx
        _refine_dl_from_pt(dl, pt, config, df=df)
        if dl.structure_start_idx != measured_start:
            # Retain the selected levels, then measure their tests and price
            # bands on the actual retained unit. Rebased points alone leave
            # padding/penetration facts from excluded candles in the result.
            active_type = pt.platform_type
            levels = {kind:[getattr(pt, kind+'_price'), 1]
                      for kind in ('resistance', 'support')
                      if getattr(pt, kind+'_price') > 0}
            pt = analyze_platform(df, dl, config, market=card.market,
                                  entry_direction=side or 'auto',
                                  candidate_levels=levels)
            if active_type:
                _set_active(pt, active_type)
            card.pt_result = pt

    # Compute available facts on the same selected window. A failed PT or
    # unresolved LK does not erase observable candle geometry. Each component
    # retains its own data/formation preconditions; entry still requires all
    # standard conditions and source/risk guards in _finalize_card.
    lk = analyze_contour(df, dl, config)
    card.lk_result = lk
    ty = analyze_squeeze(df, dl, config, platform=pt, direction=side)
    dn = analyze_momentum(df, dl, pt, ty, config, direction=side)

    if side and dn.direction not in ('', side):
        raise ValueError('DN方向与所评交易方向不一致')
    if dn.direction:
        activate_platform(pt, dn.direction)
    if card.direction_resolution.get('requested') == 'auto':
        card.analysis_direction = {'bullish':'long','bearish':'short'}.get(dn.direction, 'unknown')
        card.direction_resolution.update(direction=card.analysis_direction,
            status='observed' if dn.direction else 'not_observed',
            trigger_idx=dn.trigger_idx, momentum_direction=dn.direction)

    # The actual launch remains a legitimate dependency for SF, rather than
    # using another dimension's grade as a reason to skip it entirely.
    sf = analyze_release(df, dl, config, direction=side or '',
                         platform=pt, momentum=dn)
    if not side:
        sf.pending = True
        sf.passed = False

    card.sf_result = sf
    card.ty_result = ty
    card.dn_result = dn
    qualify_squeeze_after_launch(ty, dn)

    # ─── 7. DL参考信息：记录急跌/急涨和倾斜（不影响DL评分） ───
    _note_dl_context(card, config)

    # ─── 8. PT最后一次测试后的调整检查 ───
    _check_last_test_adjustment(card, config)

    # 更新TY的gap（使用实际触发K线位置而非结构末端）
    if ty.passed and not dn.pending and dn.trigger_idx >= 0:
        actual_gap = dn.trigger_idx - ty.squeeze_end_idx
        ty.gap_to_trigger = max(0, actual_gap)

    # ─── 汇总 ───
    if finalize:
        _finalize_card(card)
    return card


def diagnose_structure_span(df: pd.DataFrame, start: int, end: int, *,
                            direction: str, market: str, config=None) -> dict:
    """Recompute components on an assumed structure; never issue a position.

    All post-structure observations must already be frozen at the caller's
    decision cutoff. This function does not identify a teacher/model boundary,
    certify a provider, or infer missing/short direction. Default auto scoring
    keeps its original boundary detector and PT refinement unchanged.
    """
    if direction not in ('long', 'short'):
        raise ValueError('显式结构诊断须声明long或short')
    if market not in ('cn', 'hk', 'us'):
        raise ValueError('显式结构诊断缺少有效市场')
    from core.analyzer.structure import measure_explicit_structure
    from core.serializer import scorecard_to_dict, extract_grades
    config = config or AnalyzerConfig()
    frame = df.copy(deep=True)
    frame.attrs = {}
    dl = measure_explicit_structure(frame, start, end, config)
    card = ScoreCard(market=market, analysis_direction=direction, total_klines=len(frame))
    card = _analyze_selected_structure(frame, card, dl, config,
                                       refine_dl=False, finalize=False)
    serialized = scorecard_to_dict(card)
    assert (dl.structure_start_idx, dl.structure_end_idx) == (start, end)
    return dict(version='explicit-structure-conditional-v1',
                scope='conditional_on_unverified_structure_boundary',
                start_idx=start, end_idx=end, structure_count=end-start+1,
                start_time=frame.index[start].isoformat(), end_time=frame.index[end].isoformat(),
                observation_cutoff=frame.index[-1].isoformat(),
                direction=direction, market=market,
                conditional_grades=extract_grades(serialized),
                components={key:serialized[key] for key in
                            ('dl_result','pt_result','lk_result','sf_result','ty_result','dn_result')},
                independent_structure_verified=False, teacher_GT_used=False,
                automatic_boundary_detection=False, automatic_boundary_refinement=False,
                notification_eligible=False, production_quality_verified=False,
                position_recommendation=None)


def diagnose_confirmation_span(df: pd.DataFrame, start: int, end: int,
                                confirmation_start: int, confirmation_end: int, *,
                                direction: str, market: str, config=None) -> dict:
    """Measure a selected event on its visible prefix, without reselecting DN.

    The proposed structure and event remain assumptions. The comparison TY
    and platform are explicitly the existing code's measurements, not teacher
    facts or a model's semantic validation. No position/alert is produced.
    """
    if direction not in ('long', 'short'):
        raise ValueError('显式动能诊断须声明long或short')
    if market not in ('cn', 'hk', 'us'):
        raise ValueError('显式动能诊断缺少有效市场')
    if (type(confirmation_start) is not int or type(confirmation_end) is not int
            or not 0 <= confirmation_start <= confirmation_end < len(df)
            or not 1 <= confirmation_end-confirmation_start+1 <= 3
            or type(end) is not int or end > confirmation_end):
        raise ValueError('确认窗口或结构不能超出所选事件截止，且只允许连续1至3根')
    from core.analyzer.structure import measure_explicit_structure
    from core.analyzer.momentum import analyze_selected_confirmation
    from core.serializer import _serialize
    config = config or AnalyzerConfig()
    # Validate original positional identity before slicing; measure features
    # only on the prefix available at the selected confirmation's end.
    measure_explicit_structure(df, start, end, config)
    frame = df.iloc[:confirmation_end+1].copy(deep=True)
    frame.attrs = {}
    dl = measure_explicit_structure(frame, start, end, config)
    side = 'bullish' if direction == 'long' else 'bearish'
    pt = analyze_platform(frame, dl, config, market=market, entry_direction=side)
    _set_active(pt, 'resistance' if side == 'bullish' else 'support')
    ty = analyze_squeeze(frame, dl, config, platform=pt, direction=side)
    dn = analyze_selected_confirmation(frame, dl, pt, ty,
        confirmation_start, confirmation_end, config, direction=side)
    qualify_squeeze_after_launch(ty, dn)
    force_reference = dict(
        kind='code_squeeze_candidate_average_range' if ty.avg_range > 0
             else 'selected_structure_average_range',
        squeeze_start_idx=ty.squeeze_start_idx if ty.squeeze_length > 0 else None,
        squeeze_end_idx=ty.squeeze_end_idx if ty.squeeze_length > 0 else None,
        squeeze_count=ty.squeeze_length,
        squeeze_pending=ty.pending,
        value=ty.avg_range if ty.avg_range > 0 else
              float((frame.iloc[start:end+1].High-frame.iloc[start:end+1].Low).mean()),
        semantic_basis_verified=False)
    return dict(version='explicit-confirmation-conditional-v1',
        scope='conditional_on_selected_structure_and_confirmation',
        start_idx=start, end_idx=end,
        confirmation_start_idx=confirmation_start, confirmation_end_idx=confirmation_end,
        confirmation_count=confirmation_end-confirmation_start+1,
        confirmation_start_time=frame.index[confirmation_start].isoformat(),
        confirmation_end_time=frame.index[confirmation_end].isoformat(),
        observation_cutoff=df.index[-1].isoformat(),
        calculation_cutoff=frame.index[-1].isoformat(),
        later_rows_excluded=len(df)-len(frame),
        later_prices_used_in_calculation=False,
        proposal_may_have_seen_later_rows=confirmation_end < len(df)-1,
        comparison_basis_origin='existing_code_platform_and_squeeze_on_selected_prefix',
        force_reference=force_reference,
        conditional_momentum_grade='待定' if dn.pending else dn.score.name,
        platform=_serialize(pt), squeeze=_serialize(ty), momentum=_serialize(dn),
        automatic_confirmation_selection=False,
        teacher_confirmation_span_verified=False, teacher_GT_used=False,
        independent_structure_verified=False, production_quality_verified=False,
        notification_eligible=False, position_recommendation=None)



def _refine_dl_from_pt(dl, pt, config=None, *, df: pd.DataFrame):
    """
    PT→DL边界修正：用PT的触碰点范围收紧DL边界。

    如果PT第一个触碰点远在DL起点之后，说明DL结构扩展过大，
    需要收紧到PT实际活跃的范围。边界变化后必须在同一输入上重测，
    不能把旧区间的上下沿、振幅和斜率传给后续组件。
    """
    if not dl or not pt or dl.kline_count == 0:
        return
    if dl.boundary_selection_policy.startswith('price-cycle-adaptive-v'):
        # A recovered complete price cycle must not be shortened again by the
        # legacy first-touch-minus-20 rule. All components use its same scope.
        return
    if config is None:
        config = AnalyzerConfig()

    # 收集所有有效触碰点的本地索引
    all_touches = []
    if pt.resistance_touches:
        all_touches.extend([t[0] for t in pt.resistance_touches])
    if pt.support_touches:
        all_touches.extend([t[0] for t in pt.support_touches])

    if len(all_touches) < 2:
        return

    first_touch_local = min(all_touches)
    # 在第一个触碰点之前留一些缓冲（20根K线），但不超过原始起点
    buffer = 20
    new_start_local = max(0, first_touch_local - buffer)
    new_start_global = dl.structure_start_idx + new_start_local

    # 只在新起点显著靠后时才修正（至少缩减20%）
    original_length = dl.kline_count
    new_length = dl.structure_end_idx - new_start_global + 1
    if new_length < original_length * 0.8 and new_length >= 10:
        from core.analyzer.structure import measure_explicit_structure
        # Validate and measure before mutating either result. This measures the
        # selected range; it does not run another picker or change PT policy.
        measured = measure_explicit_structure(
            df, new_start_global, dl.structure_end_idx, config)
        old_start = dl.structure_start_idx
        dl.structure_start_idx = new_start_global
        dl.kline_count = new_length
        for field in ('range_high', 'range_low', 'range_pct',
                      'structure_slope', 'prior_trend_slope'):
            setattr(dl, field, getattr(measured, field))
        context_prefixes = ('结构前有急跌', '结构前有急涨',
                            '结构向右上倾斜', '结构向右下倾斜')
        dl.flaws = [flaw for flaw in dl.flaws
                    if not flaw.startswith(context_prefixes)]
        if dl.prior_trend_slope < -config.dl_steep_decline_threshold:
            dl.flaws.append(f'结构前有急跌（斜率 {dl.prior_trend_slope:.3f}%/K线）')
        elif dl.prior_trend_slope > config.dl_steep_decline_threshold:
            dl.flaws.append(f'结构前有急涨（斜率 {dl.prior_trend_slope:.3f}%/K线）')
        if dl.structure_slope > config.dl_tilt_threshold:
            dl.flaws.append(f'结构向右上倾斜（斜率 {dl.structure_slope:.3f}%/K线）')
        elif dl.structure_slope < -config.dl_tilt_threshold:
            dl.flaws.append(f'结构向右下倾斜（斜率 {dl.structure_slope:.3f}%/K线）')
        dl.reasoning = [r if r.startswith('PT修正前候选记录：')
                        else 'PT修正前候选记录：' + r for r in dl.reasoning]
        if '+pt-measurement-v1' not in dl.boundary_selection_policy:
            dl.boundary_selection_policy += '+pt-measurement-v1'
        # PT points were measured relative to the original DL start. Preserve
        # their absolute bar positions when the DL origin moves. Build fresh
        # lists because the active points normally alias one of the two sides.
        offset = new_start_global - old_start
        active_touches = pt.touch_points
        def rebase(touches):
            return [type(touch)((touch[0] - offset, *touch[1:]))
                    for touch in touches]
        pt.resistance_touches = rebase(pt.resistance_touches)
        pt.support_touches = rebase(pt.support_touches)
        if pt.platform_type == 'resistance':
            pt.touch_points = pt.resistance_touches
        elif pt.platform_type == 'support':
            pt.touch_points = pt.support_touches
        else:
            pt.touch_points = rebase(active_touches)
        # 重新判断是否通过
        dl.passed = dl.kline_count >= config.dl_min_klines
        if dl.passed:
            dl.score = GradeScore.S
        else:
            dl.score = GradeScore.C
        dl.reasoning.append(
            f"PT反推DL边界: 原始{original_length}K→修正{new_length}K"
            f"（第一个PT触碰点在原结构第{first_touch_local}根）"
        )
        dl.reasoning.append(
            f'修正后区间价格: {dl.range_low:.2f} ~ {dl.range_high:.2f}，'
            f'振幅 {dl.range_pct:.2f}%（按修正后区间重测；边界语义未验证）')


def _note_dl_context(card: ScoreCard, config: AnalyzerConfig):
    """
    记录DL的急跌/急涨和倾斜信息作为参考（不改变DL评分）。

    DL评分只看K线数量：≥90→S，<90→C。
    急跌/倾斜等信息仅作为reasoning备注，供人工参考。
    """
    dl = card.dl_result
    if not dl or dl.kline_count == 0:
        return

    steep = config.dl_steep_decline_threshold  # 0.50
    tilt = config.dl_tilt_threshold            # 0.08

    if dl.prior_trend_slope < -steep:
        dl.reasoning.append(
            f"参考: 结构前有急跌（斜率 {dl.prior_trend_slope:.3f}%/K）"
        )
    elif dl.prior_trend_slope > steep:
        dl.reasoning.append(
            f"参考: 结构前有急涨（斜率 {dl.prior_trend_slope:.3f}%/K）"
        )

    if dl.structure_slope > tilt:
        dl.reasoning.append(
            f"参考: 结构向右上倾斜（{dl.structure_slope:.3f}%/K）"
        )
    elif dl.structure_slope < -tilt:
        dl.reasoning.append(
            f"参考: 结构向右下倾斜（{dl.structure_slope:.3f}%/K）"
        )


def _check_last_test_adjustment(card: ScoreCard, config: AnalyzerConfig):
    """记录末次PT接触与TY/DN的时序；间隔不能证明调整形态合格。

    TY可以覆盖最后一次平台测试。不得将TY起点减去测试位置所得的
    负数当作“调整不足”，也不得用更早的TY或DN证明测试后的调整。
    测试前/后的老师规则边界仍待来源核验，本检查不改评级或交易资格。
    """
    pt = card.pt_result
    dl = card.dl_result
    dn = card.dn_result
    ty = card.ty_result

    if not pt or not dl or dl.kline_count == 0:
        return

    # 获取激活平台的最后一次测试索引（本地索引）
    touches = pt.touch_points
    if not touches:
        return

    last_touch_local_idx = max(touch[0] for touch in touches)
    last_touch_global_idx = dl.structure_start_idx + last_touch_local_idx

    ty_observed = bool(ty and not ty.pending and ty.squeeze_length > 0
                       and 0 <= ty.squeeze_start_idx <= ty.squeeze_end_idx)
    dn_observed = bool(dn and not dn.pending and dn.trigger_idx >= 0)
    ty_start = ty.squeeze_start_idx if ty_observed else None
    ty_end = ty.squeeze_end_idx if ty_observed else None
    trigger = dn.trigger_idx if dn_observed else None
    if not ty_observed:
        ty_relation = 'unavailable'
    elif ty_end < last_touch_global_idx:
        ty_relation = 'before_last_test'
    elif ty_start <= last_touch_global_idx:
        ty_relation = 'overlaps_last_test'
    else:
        ty_relation = 'after_last_test'
    if not dn_observed:
        dn_relation = 'unavailable'
    elif trigger < last_touch_global_idx:
        dn_relation = 'before_last_test'
    elif trigger == last_touch_global_idx:
        dn_relation = 'same_bar'
    else:
        dn_relation = 'after_last_test'

    # Only record forward distances. An earlier event has no "post-test gap".
    gap_to_ty = ty_start - last_touch_global_idx if ty_relation == 'after_last_test' else None
    gap_to_dn = trigger - last_touch_global_idx if dn_relation in ('same_bar', 'after_last_test') else None
    min_gap = config.pt_adjustment_min_bars
    event_order_conflict = bool(ty_observed and dn_observed and trigger < ty_end)
    pt.last_test_adjustment = {
        'rule_version': 'pt-ty-chronology-v1',
        'last_test_idx': last_touch_global_idx,
        'ty_start_idx': ty_start, 'ty_end_idx': ty_end,
        'dn_trigger_idx': trigger,
        'ty_relation': ty_relation, 'dn_relation': dn_relation,
        'bars_to_ty_start': gap_to_ty, 'bars_to_dn': gap_to_dn,
        'event_order_conflict': event_order_conflict,
        'adjustment_verified': None,
        'reference_min_bars': min_gap,
        'reference_threshold_is_teacher_rule': False,
        'grades_affected': False,
    }

    if ty_relation == 'overlaps_last_test':
        pt.reasoning.append(
            f"时序待核: 最后一次测试(idx={last_touch_global_idx})位于"
            f"TY区间(idx={ty_start}~{ty_end})内；区间重叠，"
            "不能用TY起点差判定调整不足，调整形态仍待核验"
        )
    elif ty_relation == 'before_last_test':
        pt.reasoning.append(
            f"时序待核: TY区间(idx={ty_start}~{ty_end})早于"
            f"最后一次测试(idx={last_touch_global_idx})，不能作为测试后的调整证据"
        )

    if dn_relation in ('before_last_test', 'same_bar'):
        pt.reasoning.append(
            f"时序待核: DN(idx={trigger})未在最后一次测试"
            f"(idx={last_touch_global_idx})之后；不能据此确认测试后的调整"
        )
    if event_order_conflict:
        pt.reasoning.append(
            f"时序待核: DN(idx={trigger})位于TY结束(idx={ty_end})之前，"
            "不能按TY完成后启动解释"
        )

    # Preserve short positive-gap observations as engineering references only.
    forward_events = [(gap_to_ty, 'TY', ty_start), (gap_to_dn, 'DN', trigger)]
    forward_events = [event for event in forward_events if event[0] is not None and event[0] > 0]
    if forward_events:
        gap, name, idx = min(forward_events)
    else:
        return
    if gap < min_gap:
        pt.reasoning.append(
            f"参考: 最后一次测试(idx={last_touch_global_idx})至"
            f"{name}(idx={idx})仅间隔{gap}根K线（工程参考值{min_gap}）；"
            "间隔不证明调整形态是否合格，不作为评级或开仓条件"
        )


def _finalize_card(card: ScoreCard):
    """汇总各维度结果，生成结论行。不做加权打分和一票否决。"""

    if card.early_terminated:
        card.overall_grade = "无法分析"
        card.action_recommendation = card.early_terminate_reason
        card.position_size = "不做"
        card.position_reason = card.early_terminate_reason
        _build_conclusions(card)
        return

    # 直接根据各维度状态生成建议（仅供参考，不做强制判断）
    if card.dl_result and not card.dl_result.passed:
        card.overall_grade = f"结构未成熟({card.dl_result.kline_count}根)"
        card.action_recommendation = "调整不到位，可继续观察"
    elif card.dn_result and card.dn_result.pending:
        card.overall_grade = "等待突破"
        card.action_recommendation = "结构已形成，等待突破K线出现"
    else:
        card.overall_grade = "六维分析完成"
        card.action_recommendation = ""

    # 仓位评估
    from core.decision import STANDARD_ANALYSIS_VERSION
    card.analysis_strategy_version = STANDARD_ANALYSIS_VERSION
    card.position_size, card.position_reason = _determine_position(card)

    # 生成结论行
    _build_conclusions(card)


def _determine_position(card: ScoreCard):
    from core.decision import standard_analysis_position
    return standard_analysis_position(card)


def _build_conclusions(card: ScoreCard):
    """
    生成精简结论行。

    格式: {方向}：DL{等级}/PT{等级}(原因)/LK{等级}(原因)/SF{级别}(原因)/TY{等级}(原因)/DN{等级}(原因)
    非S/非1st评分后面括号内附带简短原因。
    """
    card.conclusion_lines = []

    # 完全无结构 → 单行
    if card.early_terminated:
        card.conclusion_lines.append("DL? — 未检测到盘整结构")
        return

    # ─── 提取各维度分数标签（含原因） ───
    dl = card.dl_result
    if dl:
        if dl.score == GradeScore.S:
            dl_tag = "S"
        elif dl.kline_count > 0:
            dl_tag = f"C({dl.kline_count}根)"
        else:
            dl_tag = "F"
    else:
        dl_tag = "F"

    lk = card.lk_result
    if lk and lk.pending:
        lk_tag = "待定"
    elif lk:
        lk_tag = _tag_with_reason(lk.score, _get_lk_reason(lk))
    else:
        lk_tag = "?"

    sf = card.sf_result
    if sf and sf.pending:
        sf_tag = "待定"
    elif sf:
        sf_tag = _tag_sf_with_reason(sf)
    else:
        sf_tag = "--"

    ty = card.ty_result
    if ty and ty.pending:
        ty_tag = "待定"
    elif ty:
        ty_tag = _tag_with_reason(ty.score, _get_ty_reason(ty))
    else:
        ty_tag = "?"

    dn = card.dn_result
    dn_pending = dn and dn.pending
    if dn_pending:
        dn_tag = "待定"
    elif dn:
        dn_tag = _tag_with_reason(dn.score, _get_dn_reason(dn))
    else:
        dn_tag = "?"

    pt = card.pt_result
    has_resistance = (pt and pt.resistance_price > 0
                      and pt.resistance_score.value >= GradeScore.B.value)

    # Direction is an analysis fact, not a consequence of a good platform grade.
    directions = []

    observed_side = dn.direction if dn and dn.direction in ('bullish','bearish') else ''
    if observed_side:
        directions.append((observed_side, True))
    elif card.analysis_direction in ('long','short'):
        directions.append(('bullish' if card.analysis_direction == 'long' else 'bearish', True))

    if not directions:
        pt_tag = _tag_with_reason(pt.score, _get_pt_reason(pt, pt.score)) if pt else "?"
        simple_str = f"DL{_strip_reason(dl_tag)} / PT{_strip_reason(pt_tag)} / LK{_strip_reason(lk_tag)} / {_strip_reason(sf_tag)} / TY{_strip_reason(ty_tag)} / DN{_strip_reason(dn_tag)}"
        dir_label = "待定"
        card.conclusion_lines.append(f"{dir_label}：{simple_str}")
        return

    # ─── 生成结论行 ───
    for dir_type, is_main in directions:
        short = dir_type == 'bearish'
        dir_label = ("待定(空)" if short else "待定(多)") if dn_pending else ("看空" if short else "看多")
        platform_side = 'support' if short else 'resistance'
        pt_score = getattr(pt, platform_side + '_score') if pt and getattr(pt, platform_side + '_price') > 0 else GradeScore.C
        pt_tag = _tag_with_reason(pt_score, _get_pt_reason(pt, pt_score, platform_side))
        simple_str = f"DL{_strip_reason(dl_tag)} / PT{_strip_reason(pt_tag)} / LK{_strip_reason(lk_tag)} / {_strip_reason(sf_tag)} / TY{_strip_reason(ty_tag)} / DN{_strip_reason(dn_tag)}"
        card.conclusion_lines.append(f"{dir_label}：{simple_str}")


# ─── 各维度简短原因提取 ───

def _tag_with_reason(score: GradeScore, reason: str) -> str:
    """S级不带原因，其他等级带括号原因。"""
    tag = str(score)
    if score == GradeScore.S or not reason:
        return tag
    return f"{tag}({reason})"


def _strip_reason(tag: str) -> str:
    """去掉标签中括号内的原因，只保留等级。"""
    idx = tag.find('(')
    return tag[:idx] if idx >= 0 else tag


def _tag_sf_with_reason(sf) -> str:
    """SF用1st/2nd/3rd表示，非1st带原因。"""
    tag = str(sf.score)
    if sf.score == ReleaseLevel.FIRST:
        return tag
    reason = _get_sf_reason(sf)
    if reason:
        return f"{tag}({reason})"
    return tag


def _get_pt_reason(pt, pt_score: GradeScore, side: str = '') -> str:
    """PT非S评分的简短原因。"""
    if not pt or pt_score == GradeScore.S:
        return ""

    # 判断使用哪一侧的数据
    if side == 'resistance' or (not side and pt.resistance_price > 0):
        touches = pt.resistance_touch_count
        body_pens = pt.resistance_body_penetrations
        shadow_pens = pt.resistance_shadow_penetrations
        post_tests = pt.resistance_post_pen_tests
    elif side == 'support' or (not side and pt.support_price > 0):
        touches = pt.support_touch_count
        body_pens = pt.support_body_penetrations
        shadow_pens = pt.support_shadow_penetrations
        post_tests = pt.support_post_pen_tests
    else:
        touches = pt.touch_count
        body_pens = pt.penetration_count
        shadow_pens = 0
        post_tests = 0

    if touches < 3:
        return f"触碰{touches}次不足3次"
    if body_pens > 0 and post_tests < 2:
        return f"实体穿越{body_pens}次恢复不够"
    if body_pens > 0 and post_tests >= 2:
        return f"实体穿越后{post_tests}次恢复"
    if shadow_pens > 0:
        return f"影线穿越{shadow_pens}次"
    return "间隔不足"


def _get_lk_reason(lk) -> str:
    """LK非S评分的简短原因。"""
    if not lk or lk.score == GradeScore.S:
        return ""
    parts = []
    if lk.tail_break:
        parts.append("尾部破位")
    if lk.density_score < 0.4:
        parts.append("中间松散")
    if lk.symmetry_score < 0.3:
        parts.append("对称性差")
    if not parts:
        if lk.quality_score < 0.4:
            parts.append("形态杂乱")
        else:
            parts.append("轮廓瑕疵")
    return "/".join(parts[:2])


def _get_sf_reason(sf) -> str:
    """SF非1st评分的简短原因。"""
    if not sf or sf.score == ReleaseLevel.FIRST:
        return ""
    if sf.score == ReleaseLevel.SECOND:
        return f"尾部偏移{sf.tail_drift_pct:.1f}%"
    return f"尾部蹭幅大{sf.tail_drift_pct:.1f}%"


def _get_ty_reason(ty) -> str:
    """TY非S评分的简短原因。"""
    if not ty or ty.score == GradeScore.S:
        return ""
    if ty.squeeze_length < 3:
        return "小K线不足"
    if ty.slope_pct > 0.02:
        return f"斜率{ty.slope_pct:.2f}%偏大"
    if ty.squeeze_length < 4:
        return f"仅{ty.squeeze_length}根小K线"
    return "挤压不充分"


def _get_dn_reason(dn) -> str:
    """DN非S评分的简短原因。"""
    if not dn or dn.score == GradeScore.S:
        return ""
    if dn.pending:
        return "等待突破"
    parts = []
    if dn.merged_count > 1:
        parts.append(f"合并{dn.merged_count}根")
    if not dn.broke_platform:
        parts.append("未穿越平台")
    if dn.force_ratio < 1.5:
        parts.append("力度不足")
    if not parts:
        parts.append("突破质量一般")
    return "/".join(parts[:2])
