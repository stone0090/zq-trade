"""Research-only PT qualification of an actually used short price window."""

def coarse_upper_bound(bars, level, start, end, side, turns, settled):
    from core.teacher_v3_momentum import active_phase, contact_roles

    reset, visits = active_phase(contact_roles(bars, level, start, end, side))
    if reset is not None and not settled(reset):
        return None
    spans = [list(visit['span']) for visit in visits]
    separators = []
    for left, right in zip(spans, spans[1:]):
        # Even allow confirmation on the next touch bar. If this generous
        # bound fails, stricter intrabar order cannot supply another round.
        found = [pivot for pivot, _, known in turns if left[-1] < pivot <= known <= right[0]]
        if found:
            separators.append(found[-1])
    return {'band': list(level), 'reset': reset['span'] if reset else None,
            'touches': spans, 'possible_separators': separators,
            'upper_rounds': int(bool(spans)) + len(separators), 'required': 2 if reset else 3}


def envelope_review(bars, level, left, start, end, side, turns, settled):
    """Report independent tests separately from the optimistic upper bound."""
    from core.gt_platform_evidence import group_retests
    from core.types import AnalyzerConfig

    row = coarse_upper_bound(bars, level, left, end, side, turns, settled)
    if row is None:
        return None
    touches = row['touches']
    early = [a for a, b in touches if b < start]
    local = [a for a, b in touches if a >= start]
    # active_phase has already excluded visits before the last break or gap.
    overlap = max(min(bar['Close'] for bar in part) for part in
                  (bars[left:start], bars[start:end + 1])) <= min(
                      max(bar['Close'] for bar in part) for part in
                      (bars[left:start], bars[start:end + 1]))
    ownership = ('no_prefix_return' if not early else 'no_local_return' if not local
                 else 'separate_ranges' if not overlap else None)
    groups, events = group_retests(bars, touches, end, side, band=level)
    conflict = groups is None
    starts = []
    departures = []
    if groups:
        starts.append(groups[0][0][0])
        for previous, current, event in zip(groups, groups[1:], events):
            first = current[0][0]
            away = next((i for i in range(previous[-1][1] + 1, event['turn'] + 1)
                         if (bars[i]['High'] < level[0] if side == 'long'
                             else bars[i]['Low'] > level[1])), None)
            if away is not None:
                starts.append(first)
                departures.append(dict(event, away=away, returned=first))
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    span = sum(gaps)
    required = row['required']
    possible = touches[-1][1] - touches[0][0] if touches else 0
    # Do not let an ambiguous count prove failure. Even the widest possible
    # span can independently disprove a distributed set.
    width = possible if conflict else span
    concentrated = (width < (required - 1) * AnalyzerConfig().pt_min_touch_interval
                    or (touches and touches[0][0] - left > width))
    count = ('upper_bound' if row['upper_rounds'] < required else
             'insufficient' if conflict else 'merged' if len(starts) < required else None)
    distribution = 'concentrated' if concentrated else 'insufficient' if conflict else None
    failure = ownership or ('upper_bound' if count == 'upper_bound' else
                            'concentrated' if concentrated else count)
    return dict(row, prefix=early, local=local, ownership=ownership, count=count,
                distribution=distribution, conflict=conflict, rounds=None if conflict else starts,
                departures=departures, gaps=None if conflict else gaps,
                span=None if conflict else span, coverage=None if conflict else span / (end - left + 1),
                failure=failure)


def short_window_proof(bars, mark, launch, at, side, market, spans, settled):
    """Reject only when every compatible band has a definite failure."""
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.gt_platform_evidence import band_candidates
    from core.types import AnalyzerConfig

    start, end, low, high = mark
    end = min(end, launch - 1)
    minimum = AnalyzerConfig().dl_min_klines
    if not 0 < start < end < launch <= at < len(bars) or not 10 <= end - start + 1 < minimum:
        return None
    structure = spans.get('selected_structure')
    if not structure or structure[0] != start:
        return None
    parents = sorted({value[0] for width in (32, 64, 96)
                      if (value := spans.get(f'balance_envelope_{width}'))
                      and value[0] < start and end - value[0] + 1 >= minimum})
    if not parents:
        return None
    turn_side = 'low' if side == 'long' else 'high'
    turning_points, _ = confirmed_swings(DataFrame(bars[:end + 1]), SCALES[-1])
    turns = [point for point in turning_points if point[1] == turn_side]
    by_parent = []
    replacement = None
    unresolved = False
    for left in parents:
        def review(level):
            return envelope_review(bars, level, left, start, end, side, turns, settled)

        original = review((low, high))
        if original is None or original['failure'] in (None, 'insufficient'):
            return None
        # Leave the established traversal/recovery route untouched.
        if original['reset'] and original['upper_rounds'] >= original['required']:
            return None
        comparisons = []
        candidates = list(band_candidates(bars, left, end, side, market))
        regular = {src['center']: band for band, src in candidates if src['source'] == 'platform'}
        for level, source in candidates:
            if source['source'] != 'boundary_search' or level == (low, high):
                continue
            if max(low, level[0]) > min(high, level[1]):
                continue
            comparison = review(level)
            if comparison is None:
                return None
            if comparison['upper_rounds'] >= comparison['required']:
                if comparison['reset'] or original['reset']:
                    return None
                # As in waiting_platform_replacement, extra padding alone
                # cannot establish the earlier history of the cluster.
                paired = regular.get(source['center'])
                standard = review(paired) if paired else None
                if standard is None:
                    return None
                comparison['standard'] = standard
                if not standard['prefix']:
                    comparison['failure'] = 'padding_only_prefix'
                if comparison['failure'] == 'insufficient':
                    unresolved = True
                elif comparison['failure'] is None and replacement is None:
                    # Keep parent and cluster enumeration order, never rank on grades.
                    replacement = dict(span=[left, end], band=list(level), center=source['center'],
                                       reason=original['failure'], source='short_envelope')
            original_reset = original['reset']
            comparison_reset = comparison['reset']
            if original_reset and (not comparison_reset
                                   or max(original_reset[0], comparison_reset[0]) > min(original_reset[1], comparison_reset[1])):
                return None
            comparisons.append(comparison)
        if not comparisons:
            return None
        by_parent.append({'span': [left, end], 'original': original, 'comparisons': comparisons})
    proof = {'mark': list(mark), 'launch': launch, 'parents': by_parent}
    if replacement:
        proof['replacement'] = replacement
    elif unresolved:
        return None
    return proof


def rebind(market, result, worker, proof, use_selected_band):
    """Apply the waiting-platform three-round rule at the unchanged entry."""
    from scripts.v3_benchmark.modular_v5.facts import plain

    price = proof['replacement']
    pred = result['prediction']
    ty = worker.ty
    point = pred['bar'], pred['direction']

    def same_entry(row):
        return all(row[key] == pred[key] for key in ('bar', 'direction', 'entry_sha'))

    with use_selected_band(ty.engine, worker, pred, price):
        menu = ty.engine.menu(market)
        measured = worker.deps.at(ty.bank, market, menu, point)
        if not same_entry(measured) or measured['grades']['dl'] != 'S':
            return result
        # Three confirmed returns establish B, not the old band's A.
        edits = {'pt': 'B', 'lk': measured['grades']['lk']}
        trial = worker.deps.with_reference_letters(ty.bank, market, menu, measured, edits)
        if not trial['effective'] or not same_entry(trial['result']):
            return result
        rerated = plain(worker.rate(market, ty.sf.rate(market, trial['result'])))
    revised = rerated['prediction']
    grades = revised['grades']
    if (not same_entry(revised) or grades['dl'] != 'S'
            or any(grades[k] != v for k, v in edits.items())
            or any(not same_entry(rerated[key]) for key in ('sf_observation', 'ty_observation'))):
        return result
    basis = result.get('basis') or {}
    changed = [key for key in grades if grades[key] != pred['grades'][key]]
    return {**result, 'ty_reason': None, 'dn_reason': None, **rerated,
            'reselected_platform': price,
            'basis': {**basis, **(rerated.get('basis') or {}),
                      'pt_mark': [*price['span'], *price['band']], 'pt_short_window': proof,
                      'pt_rebind_reason': price['reason'],
                      'pt_line': f"原带未通过长包络复核（{price['reason']}），同段备选带独立回试达标，按新带重评。",
                      'changed_dimensions': list(dict.fromkeys((*basis.get('changed_dimensions', ()), *changed)))}}


def qualify(market, result, worker, retained_platform, settled, use_selected_band=None, base=None):
    """Apply an evidenced PT failure using the existing standard grading gate."""
    from core.types import AnalyzerConfig

    prediction = result['prediction']
    grades = prediction['grades']
    if grades['dl'] != 'S' or grades['pt'] not in {'A', 'B'}:
        return result
    launch = result['ty_observation'].get('launch')
    if launch is None:
        return result
    at, side = prediction['bar'], prediction['direction']
    basis = result.get('basis', {})
    mark = basis.get('pt_mark') or retained_platform(worker, market, prediction)
    if mark is None or min(mark[1], launch - 1) - mark[0] + 1 >= AnalyzerConfig().dl_min_klines:
        return result
    engine = worker.ty.engine
    context, spans, _, _ = engine.observations(market, at, side)
    if worker.deps.digest(context.dataset) != prediction['entry_sha']:
        raise ValueError('Formal entry changed')
    proof = short_window_proof(market['bars'], mark, launch, at, side, market['market'], spans, settled)
    if proof is None:
        return result
    if ('replacement' in proof) != (use_selected_band is not None):
        return result
    if 'replacement' in proof:
        # Probe only actual replacements, before changing the price scope.
        # Leave any native revision to the normal qualification/release chain.
        if base is None or base(market, result, worker, retained_platform) is not result:
            return result
    fixed = worker.deps.with_reference_letters
    menu = engine.menu(market)
    exact = {key: prediction[key] for key in ('bar', 'direction', 'entry_sha')}
    try:
        control = fixed(worker.ty.bank, market, menu, prediction, {key: grades[key] for key in ('pt', 'lk')})
        check = control['result'] if control['effective'] else None
        if check is None or any(check[k] != v for k, v in exact.items()):
            return result
        if any(check['grades'][k] != grades[k] for k in ('dl', 'pt', 'lk')):
            return result
        if 'replacement' in proof:
            return rebind(market, result, worker, proof, use_selected_band)
        trial = fixed(worker.ty.bank, market, menu, prediction, {'pt': 'C', 'lk': grades['lk']})
    except AssertionError as error:
        if worker.ty.editor.__globals__['unsupported_control'](error):
            return result
        raise
    if not trial['effective']:
        return result
    revised = trial['result']
    expected = {**grades, 'pt': 'C', 'sf': '不适用', 'ty': '不适用', 'dn': '不适用'}
    if any(revised[key] != value for key, value in exact.items()) or revised['grades'] != expected:
        return result
    first = proof['parents'][0]
    original = first['original']
    line = (f'共同整理段原带新增区间有 {len(original["prefix"])} 次有效反应，'
            f'宽松上限 {original["upper_rounds"]} 轮。原带与重叠备选均未通过长包络资格复核。')
    return {**result, 'prediction': revised,
            'sf_observation': {**exact, 'sf': '不适用'},
            'ty_observation': {**exact, 'ty': '不适用', 'span': None, 'launch': None},
            'ty_reason': None, 'dn_reason': None,
            'basis': {**basis, 'pt_mark': list(mark), 'pt_line': line, 'pt_short_window': proof,
                      'changed_dimensions': list(dict.fromkeys((*basis.get('changed_dimensions', ()),
                                                               'pt', 'sf', 'ty', 'dn')))}}


def install(qualification):
    """Attach to one isolated copy of the existing qualification module."""
    bindings = qualification['install'].__globals__
    original = bindings['platform_qualification']
    settled = bindings['settled_platform_traversal']

    def check(market, result, worker, retained_platform=None):
        baseline = original(market, result, worker, retained_platform)
        if baseline is not result or retained_platform is None:
            return baseline
        return qualify(market, result, worker, retained_platform, settled)

    bindings['platform_qualification'] = check

    # Resolve a replacement *before* the native scope around qualification,
    # release and standard_tail opens. Keep native recovery decisions first.
    waiting = bindings['rescore_waiting_platform']

    def select(market, result, worker, retained_platform):
        parent = waiting(market, result, worker, retained_platform)
        if parent is not result or not retained_platform:
            return parent
        return qualify(market, parent, worker, retained_platform, settled,
                       bindings['use_selected_band'], base=original)

    bindings['rescore_waiting_platform'] = select
