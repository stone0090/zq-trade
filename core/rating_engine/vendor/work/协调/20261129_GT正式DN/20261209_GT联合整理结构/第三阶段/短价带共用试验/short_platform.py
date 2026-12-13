"""Research-only PT qualification of an actually used short price window."""


def unresolved_run(reset, side):
    """An interrupted breakout, not consecutive closes continuing into launch."""
    if not reset or reset['role'] != 'unbounded_contact' or reset['side_before'] != (
            'below' if side == 'long' else 'above'):
        return None
    bodies = reset['body_reaches_far_side']
    closes = reset['origin_side_closed_beyond']
    if not closes or reset['span'][1] in closes:
        return None
    for first, second in zip(bodies, bodies[1:]):
        if second == first + 1 and (first in closes or second in closes):
            last = second
            while last + 1 in bodies:
                last += 1
            return [first, last]
    return None


def recovery(bars, level, left, end, side, settled):
    from core.gt_platform_evidence import group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles

    reset, visits = active_phase(contact_roles(bars, level, left, end, side))
    run = unresolved_run(reset, side)
    contacts = [v['span'] for v in visits]
    groups, turns = group_retests(bars, contacts, end, side, band=level) if contacts else ([], [])
    required = 2 if reset else 3
    if run:
        status = 'failed'
    elif groups is None or (reset and not settled(reset)):
        status = 'insufficient'
    else:
        status = 'passed' if len(groups) >= required else 'failed'
    return dict(span=[left, end], band=list(level), reset=reset, run=run, status=status,
                departures=[v['next_bar'] for v in visits], rounds=groups, turns=turns, required=required)


def interrupted_proof(bars, mark, parents, end, launch, side, market, settled):
    from core.gt_platform_evidence import band_candidates

    low, high = mark[2:]
    reviews = []
    for left in parents:
        original = recovery(bars, (low, high), left, end, side, settled)
        if not original['run']:
            return None
        comparisons = []
        seen = {(low, high)}
        for level, source in band_candidates(bars, left, end, side, market):
            if source['source'] != 'boundary_search' or level in seen:
                continue
            seen.add(level)
            if max(low, level[0]) > min(high, level[1]):
                continue
            review = recovery(bars, level, left, end, side, settled)
            comparisons.append(dict(review, center=source['center']))
        reviews.append(dict(span=[left, end], original=original, comparisons=comparisons))
    return dict(mark=list(mark), launch=launch, parents=reviews, interrupted=True)


def rebind(market, result, worker, proof, select_band):
    from scripts.v3_benchmark.modular_v5.facts import plain

    prediction = result['prediction']
    ty = worker.ty
    basis = result.get('basis') or {}
    # Prefer the enclosing parent that adds the least history. Measure all
    # qualified overlaps before deciding, so a wider envelope cannot mask it.
    alternatives = [item for parent in reversed(proof['parents']) for item in parent['comparisons']]
    valid = []
    if proof.get('disjoint'):
        alternatives.append(proof['disjoint'])
    uncertain = any(not p['comparisons'] for p in proof['parents'])
    for candidate in alternatives:
        if candidate['status'] != 'passed':
            uncertain |= candidate['status'] == 'insufficient'
            continue
        with select_band(ty.engine, worker, prediction, candidate):
            menu = ty.engine.menu(market)
            measured = worker.deps.at(ty.bank, market, menu, (prediction['bar'], prediction['direction']))
            rerated = plain(worker.rate(market, ty.sf.rate(market, measured)))
        revised = rerated['prediction']
        candidate['measured'] = revised['grades']
        if any(revised[k] != prediction[k] for k in ('bar', 'direction', 'entry_sha')):
            uncertain = True
            continue
        if revised['grades']['dl'] != 'S' or revised['grades']['pt'] == 'C':
            continue
        if (revised['grades']['pt'] not in ('A', 'B') or
                rerated['ty_observation']['launch'] != proof['launch']):
            uncertain = True
            continue
        valid.append((candidate, rerated))
    if valid:
        candidate, rerated = valid[0]
        revised = rerated['prediction']
        new_basis = {**basis, **(rerated.get('basis') or {})}
        new_basis['lk_line'] = f"按备选价带所属整理段重新测量，LK 为 {revised['grades']['lk']}。"
        return {**result, **rerated, 'reselected_platform': candidate,
                'basis': {**new_basis, 'pt_short_window': proof,
                          'pt_mark': [*candidate['span'], *candidate['band']],
                          'pt_line': '原带连续实体越界后未恢复，按独立回试通过的备选价带重评。',
                          'changed_dimensions': [k for k,v in revised['grades'].items()
                                                 if prediction['grades'][k] != v]}}
    if uncertain:
        return {**result, 'basis': {**basis, 'pt_short_window': proof, 'pt_line': '备选价带归属证据不足，待核。'}}
    return None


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


def short_window_proof(bars, mark, launch, at, side, market, spans, settled):
    """Require every compatible band to fail even the permissive coarse count."""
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
    if end == launch - 1 and launch == at:
        proof = interrupted_proof(bars, mark, parents, end, launch, side, market, settled)
        if proof:
            return proof
    turn_side = 'low' if side == 'long' else 'high'
    turning_points, _ = confirmed_swings(DataFrame(bars[:end + 1]), SCALES[-1])
    turns = [point for point in turning_points if point[1] == turn_side]
    by_parent = []
    for left in parents:
        original = coarse_upper_bound(bars, (low, high), left, end, side, turns, settled)
        if original is None or original['upper_rounds'] >= original['required']:
            return None
        comparisons = []
        for level, source in band_candidates(bars, left, end, side, market):
            if source['source'] != 'boundary_search' or level == (low, high):
                continue
            if max(low, level[0]) > min(high, level[1]):
                continue
            comparison = coarse_upper_bound(bars, level, left, end, side, turns, settled)
            if comparison is None or comparison['upper_rounds'] >= comparison['required']:
                return None
            original_reset = original['reset']
            comparison_reset = comparison['reset']
            if original_reset and (not comparison_reset
                                   or max(original_reset[0], comparison_reset[0]) > min(original_reset[1], comparison_reset[1])):
                return None
            comparisons.append(comparison)
        if not comparisons:
            return None
        by_parent.append({'span': [left, end], 'original': original, 'comparisons': comparisons})
    return {'mark': list(mark), 'launch': launch, 'parents': by_parent}


def qualify(market, result, worker, retained_platform, settled, select_band):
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
    if proof.get('interrupted'):
        rebound = rebind(market, result, worker, proof, select_band)
        if rebound is not None:
            return rebound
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
    if proof.get('interrupted'):
        line = '原带连续实体越界且启动前未恢复，备选均未通过。'
    else:
        line = (f'原价带按共同整理段复核，即使允许在再次触价当根确认退离，仍最多 {original["upper_rounds"]} 轮；'
                '同段重叠备选价带均未满足各自需要的试价轮数。')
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
        return qualify(market, result, worker, retained_platform, settled, bindings["use_selected_band"])

    bindings['platform_qualification'] = check
