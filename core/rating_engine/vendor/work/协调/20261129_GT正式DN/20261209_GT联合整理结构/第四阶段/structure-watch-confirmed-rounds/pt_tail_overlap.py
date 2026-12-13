"""Keep the last test counted for PT outside the same launch's adjustment."""
from statistics import median

ENTRY = ('bar', 'direction', 'entry_sha')


def level_proof(bars, left, launch, tail_start, band, side, turns, upper, settled):
    sign = 1 if side == 'long' else -1
    outer = max(sign * p for p in band)
    window = bars[tail_start:launch]
    if not window or sign * bars[launch]['Close'] <= outer:
        return None
    if all(sign * bar['Close'] > outer for bar in window):
        return None
    before = upper(bars, band, left, tail_start - 1, side, turns, settled)
    if before is None:
        return None
    with_tail = upper(bars, band, left, launch - 1, side, turns, settled)
    if with_tail is None:
        return None
    return {'before_tail': before, 'with_tail': with_tail,
            'tail_touches': [pair for pair in with_tail['touches'] if pair[1] >= tail_start]}


def audit(market, left, launch, tail_start, level, side, upper, settled):
    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.gt_platform_evidence import band_candidates

    bars = market['bars']
    if not 0 <= left < tail_start < launch < len(bars) or tail_start - left < 90:
        return None
    role = 'low' if side == 'long' else 'high'
    pivots, _ = confirmed_swings(DataFrame(bars[:launch]), SCALES[-1])
    turns = [pivot for pivot in pivots if pivot[1] == role]
    original = level_proof(bars, left, launch, tail_start, level, side, turns, upper, settled)
    if original is None:
        return None
    before = original['before_tail']
    included = original['with_tail']
    if (before['upper_rounds'] >= before['required'] or not original['tail_touches']
            or included['upper_rounds'] < included['required'] or before['reset'] != included['reset']):
        return None
    alternatives = []
    for band, source in band_candidates(bars, left, tail_start - 1, side, market['market']):
        if source['source'] != 'boundary_search' or tuple(level) == band:
            continue
        alternative = level_proof(bars, left, launch, tail_start, band, side, turns, upper, settled)
        if alternative is None:
            sign = 1 if side == 'long' else -1
            edge = max(sign * p for p in band)
            comparable = (sign * bars[launch]['Close'] > edge
                          and any(sign * b['Close'] <= edge for b in bars[tail_start:launch]))
            if comparable:
                return None
            continue
        alt_before = alternative['before_tail']
        if alt_before['upper_rounds'] >= alt_before['required']:
            return None
        alternatives.append(alternative)
    return {'parent': [left, tail_start - 1], 'tail': [tail_start, launch - 1],
            'launch': launch, 'original': original, 'alternatives': alternatives}


def apply_tail_overlap(qualification, short_rule):
    scope = qualification['install'].__globals__
    previous = scope['platform_qualification']
    upper = short_rule['coarse_upper_bound']
    settled = scope['settled_platform_traversal']

    def check(market, result, worker, retained_platform=None):
        old = previous(market, result, worker, retained_platform)
        if old is not result or retained_platform is None:
            return old
        prediction = result['prediction']
        ty = result['ty_observation']
        grades = prediction['grades']
        if grades['dl'] != 'S' or grades['pt'] not in ('A', 'B', 'S') or not ty.get('span'):
            return result
        launch = ty.get('launch')
        tail_start, tail_end = ty['span']
        if launch is None or launch != tail_end + 1 or launch > prediction['bar']:
            return result
        basis = result.get('basis', {})
        mark = basis.get('pt_mark') or retained_platform(worker, market, prediction)
        if mark is None or mark[1] != launch - 1:
            return result
        side, at = prediction['direction'], prediction['bar']
        proof = audit(market, mark[0], launch, tail_start, mark[2:], side, upper, settled)
        if proof is None:
            return result
        engine = worker.ty.engine
        try:
            menu = engine.menu(market)
            anchors = {key: prediction[key] for key in ENTRY}
            control = worker.deps.with_reference_letters(worker.ty.bank, market, menu, prediction,
                                                       {dim: grades[dim] for dim in ('pt', 'lk')})
            if not control['effective'] or any(control['result'][key] != value for key, value in anchors.items()):
                return result
            if any(control['result']['grades'][dim] != grades[dim] for dim in ('dl', 'pt', 'lk')):
                return result
            rerun = worker.deps.with_reference_letters(worker.ty.bank, market, menu, prediction,
                                                     {'pt': 'C', 'lk': grades['lk']})
        except AssertionError as error:
            if worker.ty.editor.__globals__['unsupported_control'](error):
                return result
            raise
        if not rerun['effective']:
            return result
        updated = rerun['result']
        expected = {**grades, 'pt': 'C', 'sf': '不适用', 'ty': '不适用', 'dn': '不适用'}
        if updated['grades'] != expected or any(updated[key] != value for key, value in anchors.items()):
            return result
        before = proof['original']['before_tail']
        reason = f'进入本次启动前调整之前，同一价带最多完成 {before["upper_rounds"]} 轮独立试价。'
        reason += f'K{tail_start+1}–K{tail_end+1} 的触价属于本次启动前调整。'
        changed = list(dict.fromkeys((*basis.get('changed_dimensions', ()), 'pt', 'sf', 'ty', 'dn')))
        return {**result, 'prediction': updated,
                'sf_observation': {**anchors, 'sf': '不适用'},
                'ty_observation': {**anchors, 'ty': '不适用', 'span': None, 'launch': None},
                'ty_reason': None, 'dn_reason': None,
                'basis': {**basis, 'pt_mark': list(mark), 'pt_line': reason,
                          'pt_tail_overlap': proof, 'changed_dimensions': changed}}

    scope['platform_qualification'] = check


def install(qualification, short_rule):
    apply_tail_overlap(qualification, short_rule)
    module = qualification['install'].__globals__
    previous = module['standard_tail']
    passing = {'S','A','B'}
    keys = ('bar','direction','entry_sha')

    def current_launch(market, result, worker, retained_platform=None):
        from core.teacher_v3_release import confirmation_clock

        result = previous(market, result, worker, retained_platform)
        pred, observation = result['prediction'], result['ty_observation']
        at, side = pred['bar'], pred['direction']
        grades = pred['grades']
        if (not retained_platform or grades['dl']!='S'
                or any(grades[key] not in passing for key in ('pt','lk','ty','dn'))
                or observation['launch'] != at or at < 24
                or any(pred[key]!=observation[key] for key in keys)):
            return result
        band_mark = (result.get('basis') or {}).get('pt_mark') or retained_platform(worker,market,pred)
        if not band_mark or band_mark[1] >= at:
            return result
        bars = market['bars']
        band = band_mark[2:]
        event = confirmation_clock(bars,band,[at,at],side)['bars'][0]
        if not event['open_gap_past_edge'] or not event['close_beyond']:
            return result
        sign, outer = (1,band[1]) if side=='long' else (-1,band[0])
        unit = median(row['High']-row['Low'] for row in bars[at-24:at])
        if unit <= 0 or sign*(bars[at]['Close']-outer) <= 1.5*unit:
            return result
        ty = worker.ty
        frame = ty.frame(bars[:at+1], side)
        if not frame or frame['launch'] != at:
            return result
        try:
            measured = ty.editor(market,pred,frame,lambda:ty.engine.menu(market),grade='C',exact=True)
        except AssertionError as error:
            if ty.editor.__globals__['unsupported_control'](error):
                return result
            raise
        if measured is None or any(measured[key]!=pred[key] for key in keys):
            return result
        edited = measured['grades']
        if (edited['ty']!='C' or edited['dn']!='不适用'
                or any(edited[key]!=grades[key] for key in ('dl','pt','lk','sf'))):
            return result
        basis = result.get('basis') or {}
        return {**result, 'prediction':measured,
                'ty_observation':{**observation,'ty':'C'},
                'ty_reason':'这根 K 线开盘已越过已评级的平台价带，当前实体没有穿过平台。',
                'dn_reason':None,'launch_band_event':event,
                'basis':{**basis,'pt_mark':band_mark,
                         'changed_dimensions':list(dict.fromkeys((*basis.get('changed_dimensions',()),'ty','dn')))}}

    module['standard_tail'] = current_launch
