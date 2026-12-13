"""Evaluate a waiting setup on a previously rated platform after a failed crossing."""

from statistics import median, quantiles

def resumed_wait(market, result, mark):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.gt_platform_evidence import group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.types import AnalyzerConfig

    prediction = result['prediction']
    grades = prediction['grades']
    at = prediction['bar']
    bars = market['bars']
    direction = prediction['direction']
    if (at != len(bars) - 1 or prediction['group'] != '近两周没机会'
            or grades['dl'] != 'S' or grades['pt'] not in ('S', 'A', 'B')
            or grades['lk'] not in ('S', 'A', 'B') or 'B' not in (grades['pt'], grades['lk'])
            or grades['sf'] not in ('1st', '2nd') or grades['ty'] != 'C'
            or grades['dn'] != '不适用' or not mark or direction not in ('long', 'short')):
        return None

    left, end, low, high = mark
    tail = result['ty_observation']
    if tail['span'] and tail['launch'] is not None:
        end = min(end, tail['span'][0] - 1)
    band = low, high
    minimum = AnalyzerConfig().dl_min_klines
    if not 0 <= left < end < at or end - left + 1 < minimum or not 0 < low <= high:
        return None

    reset, visits = active_phase(contact_roles(bars, band, left, end, direction))
    origin = 'below' if direction == 'long' else 'above'
    if (not reset or reset['role'] != 'crossed_and_returned'
            or reset['side_before'] != origin or reset['side_after'] != origin or reset['origin_side_closed_beyond']
            or not reset['body_reaches_far_side'] or reset['next_bar'] is None):
        return None
    active_start = reset['next_bar']
    length = end - active_start + 1
    if length < minimum:
        return None

    sign = 1 if direction == 'long' else -1
    near, outer = sorted(sign * price for price in band)
    close = sign * bars[at]['Close']
    ranges = [bar['High'] - bar['Low'] for bar in bars[at - 24:at]]
    unit = median(ranges)
    closes = [sign * bar['Close'] for bar in bars[active_start:end + 1]]
    far_side_of_balance = quantiles(closes, n=5)[0]
    depth = near - far_side_of_balance
    if unit <= 0 or not 0 < near - close <= min(3.5 * unit, 0.45 * depth):
        return None
    if any(sign * bar['Close'] > outer for bar in bars[end + 1:at + 1]):
        return None

    spans = [visit['span'] for visit in visits if visit['span'][0] >= active_start]
    rounds, retreats = group_retests(bars, spans, end, direction, band=band)
    if not rounds or len(rounds) < 3:
        return None
    first_round = rounds[0][0][0]
    last_round = rounds[-1][-1][-1]
    if first_round > active_start + length // 2 or last_round < active_start + 2 * length // 3:
        return None

    # The latest price must be recovering from a confirmed pullback inside the
    # same balance, with no newer close through the retained platform.
    frame = DataFrame(bars)
    kind, extreme = ('low', 'Low') if sign > 0 else ('high', 'High')
    local_swings = [
        {k for k, role, known in confirmed_swings(frame, scale)[0]
         if role == kind and max(last_round + 1, at - 12) <= k < known <= at}
        for scale in SCALES[:2]
    ]
    if not (turns := set.intersection(*local_swings)):
        return None
    turn = max(turns)
    turn_price = sign * bars[turn][extreme]
    if (close - turn_price < 1.5 * unit
            or any(sign * bar[extreme] < turn_price for bar in bars[turn + 1:at + 1])):
        return None

    return {'reason': 'retested_unchanged_platform_after_rejected_crossing',
            'band': mark[2:], 'span': [active_start, end], 'rejected_crossing': reset,
            'rounds': rounds, 'retreats': retreats, 'confirmed_recovery_k': turn + 1,
            'balance_depth_to_platform': depth, 'current_distance_to_platform': near - close,
            'median_range': unit}
