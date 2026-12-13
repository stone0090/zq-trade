"""Detect whether a terminal movement came from an older, occupied lower area."""

from statistics import median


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


def reoccupation(bars, at, side, end, boundary):
    """Measure both the pre-reset lower shelf and the pre-launch return to it."""
    cut = boundary['start']
    left = max(0, end - 138)
    if not 0 <= left < cut - 48 < cut < end < at < len(bars):
        return None
    sign = 1 if side == 'long' else -1
    adverse = 'Low' if sign > 0 else 'High'
    far = 'High' if sign > 0 else 'Low'
    close = [sign * r['Close'] for r in bars[:at + 1]]
    bodies = [sign * (r['Open']+r['Close'])/2 for r in bars[:at]]
    unit = median(bars[k]['High']-bars[k]['Low'] for k in range(cut-24,cut))
    if unit <= 0:
        return None
    old_floor = min(sign * bars[k][adverse] for k in range(left, cut - 24))
    old_floor_k = next(k for k in range(left, cut - 24) if sign*bars[k][adverse] == old_floor)
    local = min(range(cut, end), key=lambda k: sign*bars[k][adverse])
    local_floor = sign * bars[local][adverse]
    if old_floor_k < left + 3 or abs(local_floor - old_floor) > unit:
        return None
    if sum(v < old_floor for v in close[cut:end + 1]) > 2:
        return None
    if end - local < 8:
        return None

    # Use actual terminal consolidation before the proposed movement.
    # The movement itself is excluded from the occupied price area.
    center = median(bodies[end-7:end + 1])
    lower, upper = center - unit, center + unit
    if min(bodies[end-7:end + 1]) < lower or max(bodies[end-7:end + 1]) > upper:
        return None
    if center <= old_floor + unit or center >= median(bodies[cut-24:cut]) - unit:
        return None
    episodes = list(occupied_intervals(bodies,left,cut - 12,lower,upper,4))
    separated = [
        (a, b) for a, b in zip(episodes,episodes[1:])
        if any(median(bodies[k:k + 3]) > upper + unit for k in range(a[1]+1, b[0]-2))
    ]
    if not separated:
        return None
    top = max(sign * bars[k][far] for k in range(left, cut))
    shifted_center = median(bodies[cut-24:cut])
    if not (close[at - 1] >= shifted_center and close[at] > close[at - 1]
            and close[at] <= top + unit):
        return None
    pair = separated[-1]
    return {'inspected_range_k': [left + 1, end + 1], 'reset_k': cut + 1,
            'prior_floor': old_floor * sign, 'prior_floor_k': old_floor_k + 1,
            'new_floor': local_floor * sign, 'new_floor_k': local + 1,
            'reoccupation_range_k': [end - 6, end + 1],
            'earlier_visits_k': [[a + 1,b + 1] for a,b in pair],
            'occupied_prices': sorted([lower*sign, upper*sign]),
            'local_prior_center': shifted_center * sign,
            'old_directional_extreme': top * sign, 'typical_range': unit}


def inspect(bars,prediction):
    from core.rating_engine.dl_failed_departure import adverse_repricing
    from scripts.v3_benchmark.v3_entry_events import measure_entry

    at, side = prediction['bar'], prediction['direction']
    if at < 95:
        return None
    end = at - int(measure_entry(bars[:at+1],side)['proposal_bars'])
    boundary = adverse_repricing(bars,at,side,end)
    return reoccupation(bars,at,side,end,boundary) if boundary else None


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


def inspect_retained(bars,prediction):
    from core.rating_engine.dl_failed_departure import adverse_repricing
    from scripts.v3_benchmark.v3_entry_events import measure_entry

    at, side = prediction['bar'], prediction['direction']
    if at < 95:
        return None
    end = at - int(measure_entry(bars[:at+1],side)['proposal_bars'])
    boundary = adverse_repricing(bars,at,side,end)
    return retained_reoccupation(bars,at,side,end,boundary) if boundary else None


def first_completed_rotation(bars, proof):
    """Locate a sustained departure between two occupied shelf intervals."""
    first, second = [[a-1,b-1] for a,b in proof['previous_occupation_k']]
    old_low = min(row['Low'] for row in bars[first[0]:first[1]+1])
    old_high = max(row['High'] for row in bars[first[0]:first[1]+1])
    for start in range(first[1]+1,second[0]-2):
        close = [row['Close'] for row in bars[start:start+3]]
        if min(close)>old_high or max(close)<old_low:
            return {'start':start,'confirmed_at':start+2,'previous_area':[old_low,old_high]}
    return None
