"""Research whether the same retained platform is still worth monitoring."""

from functools import lru_cache
from statistics import median, quantiles


from collections import defaultdict
from itertools import groupby

from numpy import array_split, quantile


def isolated_failed_crossing(contact):
    outside = contact['origin_side_closed_beyond']
    return (contact['role'] == 'crossed_and_returned'
            and len(outside) == 1
            and contact['next_bar'] is not None
            and contact['side_before'] == contact['side_after']
            and contact['body_reaches_far_side'])


def retests_after_confirmed_reset(timeline):
    from core.teacher_v3_momentum import BREAKS

    contacts = list(timeline['contacts'].values())
    failed = {item['span'][0] for item in contacts if isolated_failed_crossing(item)}
    resets = [item for item in contacts
              if item['span'][0] not in failed
              and (item['role'] in BREAKS or item['body_reaches_far_side'])]
    resets.extend({'span': [row['bar'], row['bar']], 'role': 'gap_skip'}
                  for row in timeline['gap_skips'])
    reset = max(resets, key=lambda row: row['span'][-1], default=None)
    start = reset['span'][-1] + 1 if reset else timeline['first']
    visits = [item for item in contacts if item['span'][0] >= start
              and (item['role'] == 'origin_side_return' or item['span'][0] in failed)]
    return reset, visits


def price_retreat_before_return(bars, left, right, side, band):
    """Prove an inter-visit exit using full bars strictly outside the price band."""
    from statistics import median

    sign = 1 if side == 'long' else -1
    project = 'High' if sign == 1 else 'Low'
    turn = 'Low' if sign == 1 else 'High'
    boundary = min(sign * level for level in band)
    at = right[0]
    if at < 20 or at - left[-1] < 4:
        return None
    scale = median(row['High'] - row['Low'] for row in bars[at - 20:at])
    if scale <= 0:
        return None
    away = [k for k in range(left[-1] + 1, at)
            if sign * bars[k][project] <= boundary - 0.1 * scale]
    run = next((away[i:i + 3] for i in range(len(away) - 2)
                if away[i + 2] == away[i] + 2), None)
    if run is None or min(sign * bars[k][turn] for k in away) > boundary - 2 * scale:
        return None
    return {'three_away_bars': run, 'median_range': scale, 'next_contact': at}


def supported_rounds(bars, visits, end, side, band):
    """Merge contacts until the intervening return has independently verifiable evidence."""
    from core.gt_platform_evidence import group_retests

    spans = [item['span'] for item in visits]
    if not spans:
        return {'groups': [], 'evidence': []}
    groups, separator = [[spans[0]]], []
    for left, right in zip(spans, spans[1:]):
        pair, swing = group_retests(bars, [left, right], end, side, band=band)
        if pair and len(pair) == 2:
            groups.append([right])
            separator.extend(swing)
        elif fact := price_retreat_before_return(bars, left, right, side, band):
            groups.append([right])
            separator.append(fact)
        else:
            groups[-1].append(right)
    return {'groups': groups, 'evidence': separator}


def mature_watch_after_confirmed_retreat(market, pred, mark, tail):
    """Qualify only the same established platform with a current confirmed recovery."""
    from pandas import DataFrame

    from core.gt_platform_evidence import band_candidates
    from core.teacher_v3_momentum import contact_roles

    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    bars = market['bars']
    at, side = pred['bar'], pred['direction']
    typed = pred['grades']
    if at != len(bars) - 1 or side not in ('long','short') or at < 110:
        return None
    if (typed['dl'] != 'S' or typed['pt'] not in ('S','A','B') or typed['lk'] not in ('S','A','B')
            or 'B' not in (typed['pt'], typed['lk']) or typed['sf'] not in ('1st','2nd')
            or typed['ty'] not in ('C','未形成') or typed['dn'] != '不适用'):
        return None
    left, end, old_low, old_high = mark
    if tail.get('span') and tail.get('launch') is not None:
        end = min(end, tail['span'][0] - 1)
    length = end - left + 1
    if not 0 <= left < end < at or length < 90:
        return None
    sign = 1 if side == 'long' else -1
    close = sign * bars[at]['Close']
    unit = median(item['High'] - item['Low'] for item in bars[at - 24:at])
    if unit <= 0:
        return None
    direction = 'low' if sign == 1 else 'high'
    extreme = 'Low' if sign == 1 else 'High'
    frame = DataFrame(bars)
    first, second = (confirmed_swings(frame, scale)[0] for scale in SCALES[:2])
    fine_turns = {k for k, role, seen in first if role == direction and at - 12 <= k < seen <= at}
    turns = [k for k, role, seen in second if role == direction and k in fine_turns and k < seen <= at]
    if not turns:
        return None
    turn = turns[-1]
    floor = sign * bars[turn][extreme]
    if close - floor < 1.5 * unit:
        return None
    if min(sign * b[extreme] for b in bars[turn + 1:at + 1]) < floor:
        return None

    alternatives = defaultdict(dict)
    for band, source in band_candidates(bars, left, end, side, market['market']):
        if max(old_low, band[0]) > min(old_high, band[1]):
            continue
        inner, outer = sorted(sign * value for value in band)
        if not 0 < inner - close <= 3.5 * unit or close >= outer:
            continue
        timeline = contact_roles(bars, band, left, end, side)
        reset, visits = retests_after_confirmed_reset(timeline)
        active_left = reset['span'][-1] + 1 if reset else left
        active_length = end - active_left + 1
        if active_length < 90:
            continue
        result = supported_rounds(bars, visits, end, side, band)
        groups = result['groups']
        if len(groups) < 3:
            continue
        anchors = [group[0][0] for group in groups]
        last_round = groups[-1][-1][1]
        middle_start = active_left + active_length // 3
        middle_end = active_left + 2 * active_length // 3
        middle = any(group[0][0] < middle_end and group[-1][1] >= middle_start for group in groups)
        if anchors[0] > middle_start or not middle_end <= last_round < turn or not middle:
            continue
        if max(sign * row['Close'] for row in bars[end + 1:at + 1]) > outer:
            continue
        key = (source['center'], active_left)
        alternatives[key][source['source']] = (band, result)

    def same_retests(original, comparison):
        a, b = original['groups'], comparison['groups']
        return len(a) == len(b) and all(
            any(max(left[0], right[0]) <= min(left[1], right[1]) for left in x for right in y)
            for x, y in zip(a, b))

    compatible = [(active_left, value) for (_, active_left), value in alternatives.items()
                  if set(value) == {'platform','boundary_search'}
                  and same_retests(value['platform'][1], value['boundary_search'][1])]
    if len(compatible) != 1:
        return None
    active_left, measurements = compatible[0]
    (band, proof), (pair, _) = (measurements[key] for key in ('platform','boundary_search'))
    if max(band[0], pair[0]) > min(band[1], pair[1]):
        return None
    return {'reason': 'formed_same_band_wait_after_controlled_retreat',
            'original_platform': [old_low, old_high], 'alternative_platform': band,
            'comparison_platform': pair, 'span': [active_left, end], 'turn_k': turn + 1,
            'turn_price': sign * floor, 'close': sign * close, 'median_range': unit, **proof}


def confirmed_minimum(bars, visits, end, direction, band):
    from core.gt_platform_evidence import group_retests

    if not visits:
        return {'rounds': [], 'certain_retreats': [], 'unconfirmed_pairs': []}
    groups = [[visits[0]]]
    retreats, ambiguity = [], []
    for left, right in zip(visits, visits[1:]):
        split, evidence = group_retests(bars,[left,right],end,direction,band=band)
        if split is not None and len(split)==2:
            groups.append([right])
            retreats.extend(evidence)
        else:
            groups[-1].append(right)
            if split is None:
                ambiguity.append([left,right])
    return {'rounds':groups,'certain_retreats':retreats,'unconfirmed_pairs':ambiguity}


def find_retested_price(bars, market, prediction, mark, parent):
    from core.gt_platform_evidence import band_candidates
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_release import confirmation_clock

    at, side = prediction['bar'], prediction['direction']
    left, right = parent
    _, _, original_low, original_high = mark
    if not 0 <= left <= right < at == len(bars)-1 or right-left+1<90:
        return None
    span = right-left+1
    sign = 1 if side=='long' else -1
    unit = median(b['High']-b['Low'] for b in bars[at-24:at])
    if unit <= 0:
        return None
    close = sign*bars[at]['Close']
    variants = defaultdict(dict)
    for band, source in band_candidates(bars,left,right,side,market):
        near, outer = sorted(sign*x for x in band)
        if max(band[0], original_low) > min(band[1], original_high):
            continue
        if not near-2*unit <= close <= outer:
            continue
        timeline = contact_roles(bars,band,left,right,side)
        reset, visits = active_phase(timeline)
        if reset is not None or not visits:
            continue
        if any(row['close_beyond'] for row in confirmation_clock(bars,band,[right+1,at],side)['bars']):
            continue
        grouping = confirmed_minimum(bars,[row['span'] for row in visits],right,side,band)
        rounds = grouping['rounds']
        if len(rounds)<3 or rounds[0][0][0]>left+span//3 or rounds[-1][-1][1]<left+2*span//3:
            continue
        starts = [group[0][0] for group in rounds]
        if not any(left+span//3 <= k < left+2*span//3 for k in starts):
            continue
        key = source['center'], tuple(tuple(tuple(piece) for piece in group) for group in rounds)
        variants[key][source['source']] = (band,grouping)
    proofs=[]
    for alternatives in variants.values():
        if set(alternatives) != {'platform','boundary_search'}:
            continue
        (band, proof), (other, _) = alternatives['platform'], alternatives['boundary_search']
        if max(band[0],other[0]) > min(band[1],other[1]):
            continue
        proofs.append({'reason':'proven_long_parent_still_in_reach','span':[left,right],
                       'band':band,'confirming_band':other,'old_band':[original_low,original_high],
                       'current_close':bars[at]['Close'],'median_range':unit,**proof})
    if len(proofs)!=1:
        return None
    return proofs[0]


def confirmed_repricing(bars, start, end):
    """Find a durable price gap into a region that lacked prior acceptance."""
    events = {}
    for i in range(max(24, start - 1), end - 10):
        left, right = bars[i-12:i], bars[i:i+12]
        older = bars[max(0,i-56):i]
        unit = median(b['High'] - b['Low'] for b in left)
        if unit <= 0:
            continue
        for sign, far, near in ((1, 'High', 'Low'), (-1, 'Low', 'High')):
            edge = max(sign*b[far] for b in left)
            new_low = sign*bars[i][near]
            if new_low - edge < 0.35 * unit:
                continue
            old_visits = [sign*b['Close'] >= new_low for b in older]
            old_runs = [sum(1 for _ in sequence) for reached, sequence in groupby(old_visits) if reached]
            # An earlier accepted visit means the gap can remain part of the
            # same existing box, even when it leaves the last few candles.
            if any(run >= 6 for run in old_runs):
                continue
            closes_outside = [i+j for j, b in enumerate(right) if sign*b['Close'] > edge]
            if len(closes_outside) >= 9:
                events[i] = {'gap_bar': i, 'older_edge': sign*edge, 'whole_bar_near': sign*new_low,
                             'closure_evidence': closes_outside, 'older_occupancy': old_runs}
    return events



def contained_evidence(bars, start, end, at, pivots, reset):
    if not 0 <= start <= end < len(bars) or end-start+1 < 90:
        return None
    if at is not None and not end < at < len(bars):
        return None
    parent = bars[start:end+1]
    unit = median(b['High'] - b['Low'] for b in parent[-36:])
    if unit <= 0:
        return None

    closes = [row['Close'] for row in parent]
    thirds = array_split(closes, 3)
    center_low = max(quantile(part, .25) for part in thirds)
    center_high = min(quantile(part, .75) for part in thirds)
    low = max(quantile(part, .1) for part in thirds)
    high = min(quantile(part, .9) for part in thirds)
    if high - low < unit or center_low - center_high > (unit if reset else 0):
        return None

    relevant = [(k,'High' if role=='high' else 'Low')
                for k,role,confirmed in pivots if start <= k <= confirmed <= end]
    turns = [[a,b] for (a,va),(b,vb) in zip(relevant,relevant[1:])
             if va!=vb and b-a >= 5 and abs(bars[b][vb]-bars[a][va]) >= 2.5*unit]
    if len(turns) < (2 if reset else 3):
        return None
    if turns[0][0] > start + len(parent)//3 or turns[-1][1] < start + len(parent)//2:
        return None

    # The release grade owns the directional crossing. DL only needs the
    # observed candle to remain related to the established price area.
    floor, roof = min(b['Low'] for b in parent), max(b['High'] for b in parent)
    proof = {'parent':[start,end], 'common_zone':[float(low),float(high)],
             'median_bar_range':unit,'rotation_ends':turns,'repricing':reset,
             'prior_area':[floor,roof]}
    if at is None:
        return proof
    opening, closing = bars[at]['Open'], bars[at]['Close']
    if not floor <= opening <= roof or not floor-3*unit <= closing <= roof+3*unit:
        return None
    return {**proof, 'current_candle':[opening,closing]}


def contained_parent(bars, at, spans, pivots, repricing):
    long_ends = {min(span[1],at-1) for span in spans.values()
                 if span is not None and span[1] - span[0] + 1 >= 90 and at - span[1] <= 4}
    for end in long_ends:
        long_starts = [span[0] for span in spans.values() if span is not None and min(span[1],at-1)==end
                       and end-span[0]+1>=90]
        earliest = max(0, max(end-169,min(long_starts)))
        # Only start at measured boundaries or at the left end of a
        # confirmed excursion. Never backdate past the active gap.
        starts = set(long_starts)
        starts.update(k for k,_,confirmed in pivots if earliest <= k <= end-89 and confirmed<=end)
        resets = repricing(bars,max(0,earliest-16),end)
        last_reset = max(resets,default=None)
        if last_reset is not None:
            # Do not start counting the new balance during initial price discovery.
            accepted = resets[last_reset]['closure_evidence'][8]
            earliest = max(earliest, accepted)
        for start in starts:
            if not earliest <= start <= end-89:
                continue
            reset = resets.get(last_reset) if last_reset is not None and 0<=start-last_reset<=20 else None
            evidence = contained_evidence(bars,start,end,at,pivots,reset)
            if evidence is not None:
                yield evidence




def recover_wait_parent(worker, market, prediction, mark, digest):
    from pandas import DataFrame, DatetimeIndex
    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    at, side = prediction['bar'], prediction['direction']
    if mark[1]-mark[0]+1 >= 90 or at < 90:
        return None
    context, spans, _, _ = worker.ty.engine.observations(market, at, side)
    if digest(context.dataset) != prediction['entry_sha']:
        raise ValueError('当前平台检查和评级前缀不一致')
    available = spans.get('balance_envelope_64')
    if available is None or available != spans.get('balance_envelope_96'):
        return None
    bars = market['bars']
    frame = DataFrame(bars[:at])
    frame.index = DatetimeIndex(frame['time'])
    pivots, _ = confirmed_swings(frame, SCALES[-1])
    candidates = contained_parent(bars, at, {'consistent_parent': available}, pivots, confirmed_repricing)
    for proof in sorted(candidates,key=lambda evidence:tuple(evidence['parent']),reverse=True):
        parent = proof['parent']
        if parent[0]>mark[0] or parent[1]!=mark[1]:
            continue
        facts = find_retested_price(bars,market['market'],prediction,mark,parent)
        if facts is not None:
            return {**facts,'structure':proof}
    return None


PASSING = {'S', 'A', 'B'}
NO_OPPORTUNITY = '近两周没机会'


def inspect_watch(market, prediction, mark, tail, settled):
    from core.gt_platform_evidence import group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles

    at, side = prediction['bar'], prediction['direction']
    bars = market['bars']
    left, marked_end, low, high = mark
    tail_start = tail['span'][0] if tail.get('span') and tail.get('launch') is not None else at
    stop = min(marked_end + 1, tail_start, at)
    if stop - left < 90:
        return {'reason': 'parent_too_short', 'span': [left, stop-1]}
    sign = 1 if side == 'long' else -1
    band = (low, high)
    outer = max(sign * x for x in band)
    near = min(sign * x for x in band)
    closed = sign * bars[at]['Close']
    daily = bars[max(at - 24, left):at]
    unit = median(b['High'] - b['Low'] for b in daily)
    latest = bars[at]
    declared = tail.get('launch')
    grade = prediction['grades']
    # A qualified fresh move can still be in reach even when its outer
    # contour only supports the weak watch group. The closed candle must have
    # actually visited the level in this bar and finish just beyond it.
    fresh = (unit > 0 and grade['dn'] in PASSING and grade['ty'] in PASSING
             and declared is not None and at - 2 <= declared <= at
             and 0 < closed - outer <= unit
             and latest['Low'] <= high and latest['High'] >= low
             and sign * (latest['Close'] - latest['Open']) > 0)
    sample = [sign * b['Close'] for b in bars[left:stop]]
    p20, _, _, p80 = quantiles(sample, n=5)
    zone_depth = max(p80-p20, 0.)
    if grade['sf'] == '2nd' and grade['ty'] in ('C', '未形成') and grade['dn'] == '不适用':
        recent_reset, recent_visits = active_phase(contact_roles(bars, band, left, stop - 1, side))
        resumed = confirmed_band_reuse(bars, band, left, stop - 1, at, side, recent_reset,
                                      recent_visits, confirmed_minimum, settled)
        if resumed is not None:
            return resumed
    if unit <= 0 or closed > outer + unit or near - closed > min(3.5*unit, 0.45*zone_depth):
        return {'reason': 'away_from_band', 'distance': closed - outer, 'unit': unit,
                'parent_depth': zone_depth, 'band': list(band)}
    phase, visits = active_phase(contact_roles(bars, band, left, stop - 1, side))
    if phase and not settled(phase):
        return {'reason': 'incomplete_platform_reset', 'reset': phase['span']}
    spans = [row['span'] for row in visits]
    groups, witnesses = group_retests(bars, spans, stop - 1, side, band=band)
    conservative = None
    if groups is None:
        conservative = confirmed_minimum(bars, spans, stop - 1, side, band)
        groups = conservative['rounds']
        witnesses = conservative['certain_retreats']
    rounds = [[group[0][0], group[-1][1]] for group in groups]
    required = 2 if phase else 3
    evidence = {'span': [left, stop-1], 'band': list(band), 'rounds': rounds,
                'retreats': witnesses, 'required': required, 'distance': closed-outer,
                'reset': phase['span'] if phase else None}
    if conservative is not None:
        evidence['unconfirmed_pairs'] = conservative['unconfirmed_pairs']
        evidence['conservative_rounds'] = True
    if len(rounds) < required:
        reason = 'unresolved_retreat_confirmation' if conservative is not None else 'insufficient_rounds'
        return {'reason': reason, **evidence}
    if (rounds[-1][1] - left) * 3 < 2 * (stop-left):
        return {'reason': 'no_recent_test', **evidence}
    if phase is None and (rounds[0][0] - left) * 2 > stop-left:
        return {'reason': 'tests_only_near_end', **evidence}

    if fresh:
        return {**evidence, 'reason': 'fresh_platform_in_reach', 'launch': declared,
                'k': at, 'close_to_band': closed-outer,
                'terminal_range': [latest['Low'], latest['High']], 'unit': unit}

    # A newer movement to another price level must be assessed on its own;
    # the percentage cutoff concerns distance to the old level, not price.
    if tail.get('launch') is not None and tail['launch'] < at - 3:
        since_launch = [sign * b['Close'] for b in bars[tail['launch']:at+1]]
        if max(since_launch) > outer + 2 * unit and min(since_launch[-3:]) > outer + unit:
            return {'reason': 'earlier_departure_still_extended', **evidence}
    return {'reason': 'waiting_on_same_platform', **evidence}


def reject_unconfirmed_launch(worker, market, result, facts):
    from core.teacher_v3_release import confirmation_clock

    pred, observation = result['prediction'], result['ty_observation']
    at, side = pred['bar'], pred['direction']
    if (observation.get('launch') != at or not observation.get('span')
            or any(pred['grades'][dim] not in PASSING for dim in ('ty','dn'))):
        return result
    bars = market['bars']
    trace = confirmation_clock(bars,facts['band'],[observation['span'][0],at],side)['bars']
    if any(row['close_beyond'] for row in trace):
        return result
    rule = worker.ty
    anchors = ('bar','direction','entry_sha')
    letters = {dim:pred['grades'][dim] for dim in ('pt','lk','sf')}
    menu = rule.engine.menu(market)
    revise = worker.deps.with_reference_letters
    try:
        control = revise(rule.bank,market,menu,pred,letters)
        unchanged = control['result']
        # DN is a consequence of the proposed launch, and the final DN grader
        # may refine its raw passing letter. Check all inputs to DN in control.
        if (not control['effective'] or any(unchanged[key]!=pred[key] for key in anchors)
                or any(unchanged['grades'][dim]!=pred['grades'][dim] for dim in ('dl','pt','lk','sf','ty'))
                or unchanged['grades']['dn'] not in PASSING):
            return result
        trial = revise(rule.bank,market,menu,pred,{**letters,'ty':'C'})
    except AssertionError as error:
        if rule.editor.__globals__['unsupported_control'](error):
            return result
        raise
    rerated = trial['result']
    if (not trial['effective'] or any(rerated[key]!=pred[key] for key in anchors)
            or rerated['grades'] != {**pred['grades'],'ty':'C','dn':'不适用'}):
        return result

    low, high = facts['band']
    basis = result.get('basis') or {}
    return {**result,'prediction':rerated,'ty_observation':{**observation,'ty':'C'},
            'ty_reason':f'拟启动 {at+1} 根收线未越过同段平台 {low:g}–{high:g}。',
            'dn_reason':None,'launch_band_event':trace[-1],
            'basis':{**basis,'changed_dimensions':list(dict.fromkeys((*basis.get('changed_dimensions',()),'ty','dn')))}}


def install(runtime, retained_platform, settled):
    namespace = runtime['rate'].__globals__
    previous = namespace['load_candidate']

    @lru_cache(maxsize=1)
    def load():
        original, digest = previous()
        from 完整窗口介入 import upstream

        def check(job):
            carried = original(job)
            result = carried['new']
            pred = result['prediction']
            grades = pred['grades']
            market = job['chart']
            tail = result['ty_observation']
            eligible = (pred['group'] == NO_OPPORTUNITY
                        and grades['dl'] == 'S' and grades['pt'] in PASSING and grades['lk'] in PASSING
                        and 'B' in (grades['pt'], grades['lk'])
                        and grades['sf'] in ('1st','2nd'))
            if not eligible:
                return carried
            worker = upstream.clock.runtime()
            with worker.deps.threadpool_limits(limits=1):
                mark = (result.get('basis') or {}).get('pt_mark') or retained_platform(worker, market, pred)
                if not mark:
                    return carried
                if pred['bar'] < len(market['bars']) - 1:
                    launch = tail['launch']
                    if launch is None:
                        return carried
                    facts = inspect_platform_return(
                        market['bars'], mark, launch, pred['direction'], entry_end=pred['bar']
                    )
                    if facts['reason'] == 'launch_did_not_cross_bound_platform' and grades['pt'] == 'B':
                        cut = min(mark[1], launch - 1, tail['span'][0] - 1 if tail['span'] else launch - 1)
                        qualification = select_shared_band(market, mark, cut, pred['direction'], contained_evidence)
                        if qualification is not None:
                            primary = inspect_platform_return(
                                market['bars'], (*qualification['span'], *qualification['primary']['band']),
                                launch, pred['direction'], entry_end=pred['bar'])
                            other = inspect_platform_return(
                                market['bars'], (*qualification['span'], *qualification['comparison']['band']),
                                launch, pred['direction'], entry_end=pred['bar'])
                            if primary['reason'] == other['reason'] == 'completed_platform_revisit_in_reach':
                                facts = {**primary, 'original_platform_check': facts,
                                         'qualification': qualification, 'comparison_revisit': other}
                    if facts['reason'] != 'completed_platform_revisit_in_reach':
                        return {**carried, 'new': {**result, 'platform_revisit_evidence': facts}}
                    change = {**result, 'prediction': {**pred, 'group': '近2周有机会'},
                              'platform_revisit_evidence': facts}
                    return {**carried, 'new': change}
                facts = inspect_watch(market, pred, mark, tail, settled)
                if facts['reason']=='parent_too_short':
                    recovered = recover_wait_parent(worker,market,pred,mark,digest)
                    if recovered is not None:
                        facts = recovered
                        result = reject_unconfirmed_launch(worker,market,result,facts)
                        pred = result['prediction']
                if facts['reason'] in {'away_from_band','insufficient_rounds','unresolved_retreat_confirmation'}:
                    proven_wait = mature_watch_after_confirmed_retreat(market, pred, mark, tail)
                    if proven_wait is not None:
                        facts = {**proven_wait, 'original_watch_check': facts}
            if facts['reason'] not in {'waiting_on_same_platform','fresh_platform_in_reach','proven_long_parent_still_in_reach',
                                      'resumed_wait_after_completed_return','formed_same_band_wait_after_controlled_retreat'}:
                return carried
            change = {**result, 'prediction': {**pred, 'group': '近2周有机会'},
                      'current_watch_evidence': facts}
            return {**carried, 'new': change}

        return check, digest

    namespace['load_candidate'] = load


def inspect_platform_return(bars, mark, launch, direction, *, entry_end=None):
    from core.teacher_v3_momentum import contact_roles
    from core.teacher_v3_release import confirmation_clock

    left, right, low, high = mark
    last = len(bars) - 1
    band = low, high
    if entry_end is None:
        entry_end = launch
    first = max(launch, right + 1)
    if not (0 <= left <= right < entry_end < last and 24 <= first <= entry_end and 0 < low <= high):
        return {'reason': 'no_separate_closed_revisit', 'band': list(band)}
    clock = confirmation_clock(bars, band, (first, last), direction)
    departure = next((bar for bar in clock['bars'][:entry_end - first + 1]
                      if bar['body_through_outer_edge'] and bar['phase'] == 'first_outside_close'), None)
    if departure is None:
        return {'reason': 'launch_did_not_cross_bound_platform', 'band': list(band)}
    launch = departure['id']
    following = clock['bars'][launch - first + 1:]

    timeline = contact_roles(bars, band, launch - 1, last, direction)
    returns = [visit for visit in timeline['contacts'].values()
               if visit['span'][0] > launch and visit['role'] == 'opposite_side_return']
    if not returns:
        return {'reason': 'no_separate_closed_revisit', 'band': list(band)}

    sign, inner, outer = (1, low, high) if direction == 'long' else (-1, high, low)
    recent = returns[-1]
    result = {'band': list(band), 'platform_span': [left, right], 'launch': launch,
              'revisit_span': recent['span'], 'revisit_confirmed_at': recent['next_bar'],
              'cutoff': last}
    if any(sign * (bar['ohlc'][-1] - inner) < 0 for bar in following):
        return {**result, 'reason': 'closed_back_through_platform'}

    unit = median(bar['High'] - bar['Low'] for bar in bars[launch - 24:launch])
    distance = sign * (bars[-1]['Close'] - outer)
    if not 0 < distance <= unit:
        return {**result, 'reason': 'terminal_close_outside_platform_reach',
                'close_to_band': distance, 'unit': unit}
    return {**result, 'reason': 'completed_platform_revisit_in_reach',
            'close_to_band': distance, 'unit': unit}


def select_shared_band(market, mark, end, direction, structure_check):
    from pandas import DataFrame, DatetimeIndex
    from core.analyzer.contour import analyze_contour
    from core.analyzer.platform import analyze_platform
    from core.analyzer.structure import measure_explicit_structure
    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.gt_platform_evidence import band_candidates, group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.types import AnalyzerConfig

    left, _, low, high = mark
    observed = market['bars'][:end + 1]
    minimum = AnalyzerConfig().dl_min_klines
    if not 0 <= left <= end < len(market['bars']) or end - left + 1 < minimum:
        return None
    frame = DataFrame(observed)
    frame.index = DatetimeIndex(frame['time'])
    pivots, _ = confirmed_swings(frame, SCALES[-1])

    def visits(start, band):
        reset, contacts = active_phase(contact_roles(observed, band, start, end, direction))
        groups, turns = group_retests(observed, [item['span'] for item in contacts], end, direction, band=band)
        return reset, groups, turns

    def same_rounds(first, second):
        return len(first) == len(second) and all(
            any(max(a, c) <= min(b, d) for a, b in old for c, d in new)
            for old, new in zip(first, second)
        )

    baseline_reset, baseline_rounds, _ = visits(left, (low, high))
    if baseline_reset is None or not baseline_rounds or len(baseline_rounds) < 3:
        return None
    start = baseline_reset['span'][-1] + 1
    if end - start + 1 < minimum:
        return None
    structure = structure_check(observed, start, end, None, pivots, None)
    if structure is None:
        return None
    measured = measure_explicit_structure(frame, start, end)
    contour = str(analyze_contour(frame, measured).score)
    if contour not in ('S', 'A', 'B'):
        return None

    kind, entry_direction = ('resistance', 'bullish') if direction == 'long' else ('support', 'bearish')
    sign = 1 if direction == 'long' else -1
    outer = high if sign > 0 else low
    candidates = {}
    for band, source in band_candidates(observed, left, end, direction, market['market']):
        if max(low, band[0]) > min(high, band[1]):
            continue
        reset, _, _ = visits(left, band)
        if reset is None or reset['span'][-1] != start - 1:
            continue
        measured_band = analyze_platform(
            frame, measured, market=market['market'], entry_direction=entry_direction,
            candidate_levels={kind: (source['center'], source['frequency'])},
            boundary_search=source['source'] == 'boundary_search')
        level = tuple(float(getattr(measured_band, f'{kind}_zone_{edge}')) for edge in ('low', 'high'))
        if (str(getattr(measured_band, f'{kind}_score')) != 'B'
                or max(low, level[0]) > min(high, level[1])
                or sign * (level[1] if sign > 0 else level[0]) >= sign * outer):
            continue
        later_reset, rounds, turns = visits(start, level)
        if later_reset is not None or not rounds or not same_rounds(baseline_rounds, rounds):
            continue
        candidates.setdefault(source['center'], {})[source['source']] = {
            'band': list(level), 'rounds': rounds, 'retreats': turns}
    paired = []
    for center, sources in candidates.items():
        if set(sources) != {'platform', 'boundary_search'}:
            continue
        primary, comparison = sources['platform'], sources['boundary_search']
        if (max(primary['band'][0], comparison['band'][0]) <= min(primary['band'][1], comparison['band'][1])
                and same_rounds(primary['rounds'], comparison['rounds'])):
            paired.append({'span': [start, end], 'center': center, 'dl': 'S', 'pt': 'B', 'lk': contour,
                           'original_band': [low, high], 'original_rounds': baseline_rounds,
                           'structure': structure, 'primary': primary, 'comparison': comparison})
    return paired[0] if len(paired) == 1 else None


def confirmed_band_reuse(bars, band, left, end, at, side, later_reset, visits, group_visits, settled):
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_release import confirmation_clock

    if (later_reset is None or later_reset['role'] != 'through_toward_origin'
            or not settled(later_reset) or not visits):
        return None
    sign = 1 if side == 'long' else -1
    near,outer = sorted(sign * price for price in band)
    if sign * bars[at]['Close'] >= near:
        return None
    last_return = later_reset['span'][0]
    observed = contact_roles(bars, band, left, end, side)
    older_departure = [
        contact for contact in observed['contacts'].values()
        if contact['role'] == 'through_toward_opposite' and contact['span'][-1] < last_return
    ]
    if len(older_departure) != 1:
        return None
    start, last = older_departure[0]['span']
    older_reset, old_visits = active_phase(contact_roles(bars, band, left, start - 1, side))
    if older_reset is not None or not old_visits:
        return None
    old_rounds = group_visits(bars, [visit['span'] for visit in old_visits], start-1, side, band)['rounds']
    if len(old_rounds) < 3 or old_rounds[0][0][0] > left + (start-left)//2:
        return None
    outside_closes = confirmation_clock(bars, band, [start,last_return-1], side)['bars']
    maintained = next(([earlier['id'],latest['id']]
                       for earlier, latest in zip(outside_closes, outside_closes[1:])
                       if earlier['id'] >= last and earlier['close_beyond'] and latest['close_beyond']), None)
    if maintained is None:
        return None
    # The return and the confirmed approach after it must be distinct
    # events. A single touch on the way back does not validate the old band.
    last_visit = visits[-1]['span']
    if not later_reset['span'][-1] < last_visit[0] <= last_visit[1] < at:
        return None
    extreme = 'Low' if side == 'long' else 'High'
    before_visit = range(later_reset['span'][-1] + 1,last_visit[0])
    if not before_visit:
        return None
    bottom = min(before_visit, key=lambda k: sign * bars[k][extreme])
    floor = sign * bars[bottom][extreme]
    middle = (floor+near)/2
    recent = [sign * row['Close'] for row in bars[at-2:at+1]]
    unit = median(row['High'] - row['Low'] for row in bars[max(left,at-24):at])
    if floor >= near or len(recent) != 3 or min(recent) <= middle or near - recent[-1] > 3.5 * unit:
        return None
    return {'reason':'resumed_wait_after_completed_return', 'span':[left,end], 'band':list(band),
            'departure':older_departure[0]['span'], 'maintained_outside_close':maintained,
            'return':later_reset['span'],'after_return_visit':last_visit,
            'original_rounds':old_rounds,'close_to_band':sign * bars[at]['Close'] - outer,
            'post_return_extreme':bottom,'post_return_distance_limit':3.5*unit,
            'half_recovery_level':sign*middle,'recent_closes':[sign*value for value in recent]}
