"""Check whether a failed directional displacement separates two DL areas."""
from statistics import median


def completed_reversal(bars, at, direction, end):
    sign = 1 if direction == 'long' else -1
    if not 0 <= end < at < len(bars):
        return None
    close = [sign * bar['Close'] for bar in bars[:at + 1]]
    near = 'Low' if sign == 1 else 'High'
    far = 'High' if sign == 1 else 'Low'
    for index in range(max(90, end - 88), end - 23):
        # The whole body opens outside the high/low of a complete preceding window.
        edge = max(sign * bar[far] for bar in bars[index - 90:index])
        gap = sign * bars[index][near] > edge
        if not gap or close[index] <= edge:
            continue
        advance = close[index] - min(close[index-24:index])
        before = median(close[index-24:index])
        wiggle = median(bar['High'] - bar['Low'] for bar in bars[index-24:index])
        if wiggle <= 0 or median(close[index-12:index]) - median(close[index-24:index-12]) < wiggle:
            continue
        if advance < 4 * wiggle or close[index] - before < 3 * wiggle:
            continue
        after = close[index+1:end+1]
        if median(after[-12:]) >= before - wiggle or max(after[-12:]) >= edge:
            continue
        if max(after[12:], default=close[index]) >= close[index]:
            continue
        return dict(start=index+1, end=end, high_at=index, source='独立跳离先前区间后持续回落')
    return None


def adverse_repricing_before_reoccupation(bars, at, side, end):
    sign = 1 if side == 'long' else -1
    if not 0 <= end < at < len(bars):
        return None
    close=[sign*b['Close'] for b in bars[:at]]
    body=[sign*(b['Open']+b['Close'])/2 for b in bars[:at]]
    for i in range(max(48,end-88),end-17):
        unit=median(b['High']-b['Low'] for b in bars[i-24:i])
        if unit<=0:
            continue
        earlier=median(body[i-48:i-24])
        prior=median(body[i-24:i])
        if prior-earlier < unit or close[i-1]-close[i]<2*unit:
            continue
        if max(close[i:i+3])>=min(body[i-24:i]) or not all(v<prior for v in close[i+3:end+1]):
            continue
        if prior - max(median(body[i:i+12]),median(body[end-11:end+1]))<unit:
            continue
        if min(close[i:i+12]) > earlier-unit:
            continue
        return {'start':i,'end':end}
    return None


def release_without_rebuilt_balance(bars, at, direction):
    """Bound the latest DL when an adverse release breaks the prior balance."""
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.types import AnalyzerConfig

    required = AnalyzerConfig().dl_min_klines
    if not required <= at < len(bars):
        return None
    visible = bars[:at + 1]
    frame = DataFrame(visible)
    scale = SCALES[-1]
    pivots, _ = confirmed_swings(frame, scale)
    sign = 1 if direction == 'short' else -1
    adverse_turn = 'high' if direction == 'short' else 'low'
    extreme = 'High' if direction == 'short' else 'Low'
    closes = [sign * bar['Close'] for bar in visible]

    for position in range(len(pivots) - 1, 1, -1):
        peak, role, confirmed = pivots[position]
        if role != adverse_turn or not 0 < at - peak < required:
            continue
        preceding = [(index, kind) for index, kind, when in pivots[:position]
                     if peak - required <= index and when < peak]
        prior_extrema = [index for index, kind in preceding if kind == adverse_turn]
        if len(prior_extrema) < 2:
            continue
        first, previous = prior_extrema[-2:]
        departure = next((index for index, kind in reversed(preceding)
                          if previous < index and kind != adverse_turn), None)
        if departure is None:
            continue
        edge = max(sign * bar[extreme] for bar in visible[first:departure + 1])
        if closes[peak] <= edge:
            continue
        accepted = [index for index in range(departure + 1, confirmed) if closes[index] > edge]
        if not any(b == a + 1 for a, b in zip(accepted, accepted[1:])):
            continue
        start = next((index for index in range(peak + 1, at) if closes[index] <= edge), None)
        if start is None:
            continue
        center = median(closes[first:departure + 1])
        recent = closes[start:]
        if max(recent) > edge or max(recent[len(recent) // 2:]) >= center:
            continue
        turns, _ = confirmed_swings(frame.iloc[start:], scale)
        if {kind for _, kind, _ in turns} == {'high', 'low'}:
            continue
        return {
            'start': start, 'end': at - 1, 'source': '反向释放越过前区后，当前段尚未形成独立往返',
            'previous_balance': [first, departure], 'outside_closes': accepted,
            'departure_peak': peak, 'confirmed_at': confirmed,
        }
    return None


def install(runtime, rerate):
    from functools import lru_cache
    namespace = runtime['rate'].__globals__
    previous = namespace['load_candidate']

    @lru_cache(maxsize=1)
    def load():
        evaluate, digest = previous()
        # The upstream loader registers the shared vendored modules and their bindings.
        from v3_entry_events import measure_entry

        def grade(job):
            result = evaluate(job)
            rating = result['new']
            prediction = rating['prediction']
            if prediction['grades']['dl'] != 'S':
                return result
            bars = job['chart']['bars']
            at = prediction['bar']
            direction = prediction['direction']
            end = at - int(measure_entry(bars[:at+1], direction)['proposal_bars'])
            cutoff = completed_reversal(bars, at, direction, end)
            if not cutoff and prediction['grades']['pt'] == 'C':
                cutoff = release_without_rebuilt_balance(bars, at, direction)
            if not cutoff:
                cutoff = adverse_repricing(bars, at, direction, end)
                if not cutoff:
                    return result
                from 完整窗口介入 import upstream
                worker = upstream.clock.runtime()
                with worker.deps.threadpool_limits(limits=1):
                    observed, _, counts, _ = worker.ty.engine.observations(job['chart'], at, direction)
                if worker.deps.digest(observed.dataset) != prediction['entry_sha']:
                    raise ValueError('DL 反向换区未绑定到同一收线')
                if not 0 < (counts.get('selected_structure') or 0) < 90:
                    return result
                if not any(counts.get(f'balance_envelope_{width}', 0) >= 90 for width in (32, 64, 96)):
                    return result
                cutoff['source'] = '顺向运行后出现反向换区并持续处于前区中枢之外'
            corrected = rerate(job['chart'], rating, cutoff)
            return {**result, 'new':{**corrected, 'dl_boundary':cutoff}}
        return grade, digest

    namespace['load_candidate'] = load


def occupied_intervals(bodies, left, right, lower, upper, min_length):
    start = None
    for k in range(left, right + 1):
        within = k < right and lower <= bodies[k] <= upper
        if within and start is None:
            start = k
        if not within and start is not None:
            if k - start >= min_length:
                yield [start, k - 1]
            start = None

def retained_reoccupation(bars, at, side, end, boundary):
    """Confirm occupancy before the latest directional bodies approach the middle."""
    cut = boundary['start']
    left = max(0, end-138)
    if not 0 <= left < cut-48 < cut < end < at < len(bars):
        return None
    sign = 1 if side == 'long' else -1
    near = 'Low' if sign>0 else 'High'
    far = 'High' if sign>0 else 'Low'
    visible = bars[:at+1]
    close = [sign*b['Close'] for b in visible]
    price = [sign*(b['Open']+b['Close'])/2 for b in visible]
    unit = median(bars[k]['High']-bars[k]['Low'] for k in range(cut-24,cut))
    if unit<=0:
        return None
    original_middle = median(price[cut-24:cut])
    old = min(range(left,cut-24),key=lambda k:sign*bars[k][near])
    newest = min(range(cut,end),key=lambda k:sign*bars[k][near])
    floor, current = (sign*bars[k][near] for k in (old,newest))
    outer = max(sign*bars[k][far] for k in range(left,cut))
    if (old<left+3 or abs(floor-current)>unit
            or sum(v<floor for v in close[cut:end+1])>2
            or end-newest<8
            or not original_middle+.5*unit <= close[at] <= outer+unit):
        return None

    for shelf_end in range(end,end-3,-1):
        sleeve = price[shelf_end-5:shelf_end+1]
        middle = median(sleeve)
        a,b = middle-unit,middle+unit
        if min(sleeve)<a or max(sleeve)>b or not floor+unit<middle<original_middle-unit:
            continue
        after_shelf = close[shelf_end:at+1]
        if not all(u<v for u,v in zip(after_shelf,after_shelf[1:])) or close[at]<=b:
            continue
        older_intervals = list(occupied_intervals(price,left,cut-12,a,b,4))
        separated = [
            (one,two) for one,two in zip(older_intervals,older_intervals[1:])
            if shelf_end-one[0]+1>=90
            and any(abs(median(price[k:k+3])-middle)>2*unit for k in range(one[1]+1,two[0]-2))
        ]
        if not separated:
            continue
        return {'reset_k':cut+1, 'before_latest_move_k':shelf_end+1, 'earlier_floor_k':old+1,
                'later_floor_k':newest+1, 'turning_prices':[floor*sign,current*sign],
                'previous_occupation_k':[[u+1,v+1] for u,v in separated[-1]],
                'regained_occupation_k':[shelf_end-4,shelf_end+1],
                'shared_area':sorted([sign*a,sign*b]), 'reached_old_midpoint':sign*original_middle,
                'typical_range':unit, 'inspected_k':[left+1,at+1]}
    return None

_reoccupied_older_shelf = retained_reoccupation


def adverse_repricing(bars, at, side, end):
    reset = adverse_repricing_before_reoccupation(bars, at, side, end)
    if reset and _reoccupied_older_shelf(bars, at, side, end, reset):
        return None
    return reset
