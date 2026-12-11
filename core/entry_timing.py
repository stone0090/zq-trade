"""Bound a standard entry's age without relabelling the strongest DN as birth.

The teacher distinguishes launch from level crossing and candle merging. Here
only the existing code's TY episode bounds the earliest/latest possible launch;
it does not identify an independently verified semantic launch candle.
"""

VERSION = 'standard-launch-window-v1'
MAX_ENTRY_BARS = 3
MAX_TY_GAP = 1


def entry_timing_review(card):
    result = dict(version=VERSION, status='unknown', maximum_entry_bars=MAX_ENTRY_BARS,
                  maximum_standard_TY_gap=MAX_TY_GAP,
                  origin_basis='code_TY_episode_bounds_not_selected_strongest_DN',
                  first_launch_semantically_verified=False,
                  clock_basis='supplied_bar_positions_not_wall_clock_freshness',
                  source_refs=['W20260801-QA7187-7257', 'W20260801-C013', 'NOTE-057'],
                  reason='缺少同一输入的TY与启动时序证据，不能用合并根数代替入场时效')
    if not isinstance(card, dict):
        return result
    source = card.get('input_evidence') or {}
    dataset = source.get('dataset') if isinstance(source, dict) else None
    bars = dataset.get('bars') if isinstance(dataset, dict) else None
    count = card.get('total_klines')
    if isinstance(bars, list):
        if not bars:
            return {**result, 'reason':'冻结行情为空，入场时效待核'}
        if count not in (None, 0, len(bars)) or type(count) is bool:
            return {**result, 'reason':'输入根数与冻结行情不一致，入场时效待核'}
        count = len(bars)
    if type(count) is not int or count <= 0:
        return result
    ty, dn = card.get('ty_result'), card.get('dn_result')
    if not isinstance(ty, dict) or not isinstance(dn, dict):
        return result
    a, b, length = (ty.get(k) for k in
                    ('squeeze_start_idx', 'squeeze_end_idx', 'squeeze_length'))
    trigger, merged = dn.get('trigger_idx'), dn.get('merged_count')
    if (ty.get('pending', True) is not False or ty.get('passed') is not True
            or dn.get('pending', True) is not False or dn.get('direction') not in ('bullish','bearish')
            or any(type(v) is not int for v in (a, b, length, trigger, merged))
            or not 0 <= a <= b < count or length != b-a+1 or length < 4
            or not 0 <= trigger < count or not 1 <= merged <= 3):
        return result
    expected = {'long':'bullish','short':'bearish'}.get(card.get('analysis_direction'))
    if expected and dn['direction'] != expected:
        return result
    selected_start = trigger-merged+1
    if selected_start <= b:
        return {**result, 'reason':'所选动能与TY区间重叠，不能据此确定原启动时效'}
    # An admissible standard launch follows TY, with at most one intervening
    # bar. A later stronger candidate cannot move these episode bounds forward.
    earliest = b+1
    latest = min(b+MAX_TY_GAP+1, selected_start)
    youngest, oldest = count-latest, count-earliest
    result.update(observation_idx=count-1, total_klines=count,
                  TY_start_idx=a, TY_end_idx=b, selected_confirmation_idx=trigger,
                  selected_confirmation_start_idx=selected_start,
                  earliest_possible_launch_idx=earliest, latest_possible_launch_idx=latest,
                  minimum_launch_age_bars=youngest, maximum_launch_age_bars=oldest,
                  selected_confirmation_age_bars=count-trigger)
    if youngest > MAX_ENTRY_BARS:
        return {**result, 'status':'expired',
                'reason':f'按当前TY所属启动范围至少已到第{youngest}根，超过三根入场窗口；须重新核对新结构与新启动'}
    if oldest <= MAX_ENTRY_BARS:
        return {**result, 'status':'within_code_episode_bounds',
                'reason':'仅在当前TY识别与至多一根间隔成立的前提下，启动时效位于三根内；不单独授予交易资格'}
    return {**result, 'reason':f'当前TY对应启动可能已到第{youngest}至{oldest}根，跨越三根界限；原启动位置待核'}
