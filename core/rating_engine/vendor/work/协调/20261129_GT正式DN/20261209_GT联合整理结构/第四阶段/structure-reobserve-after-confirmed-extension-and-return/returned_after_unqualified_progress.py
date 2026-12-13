"""Measure a completed extension and return after an unqualified historical attempt."""


def returned_after_unqualified_progress(bars, point):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (last - at < 5 or side not in ('long', 'short') or point['grades']['dl'] != 'C'
            or point['group'] != '近两周没机会'):
        return None
    sign = 1 if side == 'long' else -1
    outward, kind = ('High', 'high') if sign == 1 else ('Low', 'low')
    opened, initial_close = [sign * bars[at][field] for field in ('Open', 'Close')]
    outer = sign * bars[at][outward]
    if initial_close <= opened:
        return None
    final = bars[-2:]
    if not all(opened <= sign * bar['Close'] < initial_close and sign * bar[outward] < outer for bar in final):
        return None

    consecutive = [k for k in range(at + 1, last - 2)
                   if min(sign * bars[j]['Close'] for j in (k, k + 1)) > outer]
    if not consecutive:
        return None

    frame = DataFrame(bars)
    pivots = [{k: seen for k, role, seen in confirmed_swings(frame, scale)[0]
               if role == kind and consecutive[0] <= k < seen <= last and sign * bars[k]['Close'] > outer}
              for scale in SCALES[-2:]]
    shared = pivots[0].keys() & pivots[1].keys()
    if not shared:
        return None
    pivot = max(shared)
    return {'previous_attempt_k': at + 1, 'advance_closes_k': [consecutive[0] + 1, consecutive[0] + 2],
            'outer_price': sign * outer, 'confirmed_pivot_k': pivot + 1,
            'known_k': max(level[pivot] for level in pivots) + 1,
            'return_to_original_body_k': [last, last + 1], 'terminal_close': bars[-1]['Close']}
