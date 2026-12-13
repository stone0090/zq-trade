"""SF: distinguish failed probes of the active PT edge from an earlier release."""
from math import isfinite

QUALIFIED = {'S', 'A', 'B'}
ANCHOR = ('bar', 'direction', 'entry_sha')
EPSILON = 1e-8


def qualified(prediction, observation):
    grades = prediction['grades']
    return (grades['dl'] == 'S' and grades['pt'] in QUALIFIED and grades['lk'] in QUALIFIED
            and grades['sf'] == '2nd' and observation['sf'] in ('1st', '2nd')
            and all(prediction[k] == observation[k] for k in ANCHOR))


def failed_probes(bars, prediction, platform, launch, ranked):
    if not platform:
        return None
    left, right, low, high = platform
    if not (all(isfinite(x) for x in (low, high)) and low <= high
            and 0 <= left < right < launch <= prediction['bar'] < len(bars)):
        return None

    sign = 1 if prediction['direction'] == 'long' else -1
    inner, edge = sorted((sign * low, sign * high))
    opening = sign * bars[launch]['Open']
    close = sign * bars[launch]['Close']
    if not (opening <= edge + EPSILON < close):
        return None
    boundary_wick = 'Low' if sign == 1 else 'High'
    prior_outside = [i for i in range(left, launch) if sign * bars[i]['Close'] > edge + EPSILON]
    # A completed candle wholly beyond the band is evidence of price acceptance.
    if not prior_outside or any(sign * bars[i][boundary_wick] > edge + EPSILON for i in prior_outside):
        return None
    if not any(sign * bars[i]['Close'] < inner - EPSILON for i in range(prior_outside[-1]+1, launch)):
        return None

    # Keep the existing SF detector's threshold. Do not count earlier structures or
    # a movement that establishes a new accepted close before this launch.
    closes = [sign * bar['Close'] for bar in bars[:launch]]
    runs = [(start, end) for start, end, score in ranked if score > .5]
    if not runs or any(not left < start <= end < launch or
                       max(closes[start:end+1]) > max(edge, max(closes[left:start])) + EPSILON
                       for start,end in runs):
        return None
    return {'platform': list(platform), 'launch': launch, 'probes': prior_outside,
            'ranked_count': len(runs)}


def contained_release_runs(bars, prediction, platform, launch, ranked, *, below_band=False):
    """Check whether all detected earlier runs stayed inside a retained platform."""
    left, right, lower, upper = platform
    at = prediction['bar']
    if not (0 <= left < right < launch <= at < min(launch + 3, len(bars))):
        return []

    sign = 1 if prediction['direction'] == 'long' else -1
    edge = upper if sign > 0 else -lower
    closes = [sign * bar['Close'] for bar in bars[:at+1]]
    if closes[launch - 1] > edge:
        return []
    if below_band:
        near = lower if sign > 0 else -upper
        toward_band = 'High' if sign > 0 else 'Low'
        if (prediction['grades']['dn'] != 'C'
                or any(sign * bar[toward_band] >= near for bar in bars[launch:at+1])
                or accepted_advance_after_deepest_retracement(bars, left, launch, prediction['direction'])):
            return []
    elif closes[at] <= edge:
        return []

    runs = {(start, end) for start, end, strength in ranked if strength > .5}
    if not runs:
        return []
    # Earlier prices can precede the active side of the range. Start at the
    # last return through this platform and require every candidate to follow it.
    active_left = 1 + max((i for i in range(left, launch) if closes[i] > edge), default=left - 1)
    for start, end in runs:
        if not active_left < start <= end < launch - 1:
            return []
        prior = closes[active_left:start]
        if max(closes[start:end+1]) > max(prior) or not any(min(prior) <= price <= max(prior)
                                                           for price in closes[end+1:launch]):
            return []
    groups = []
    for start, end in sorted(runs):
        if groups and start <= groups[-1][1]:
            groups[-1][1] = max(end, groups[-1][1])
        else:
            groups.append([start, end])
    if len(groups) < 2:
        return []

    # A contained earlier movement can still be a real release. Confirm that
    # each earlier group actually returned to its start before the next run.
    adverse = 'Low' if sign > 0 else 'High'
    for (start, end), (next_start, _) in zip(groups, groups[1:]):
        origin = sign * bars[start]['Open']
        if min(sign * bar[adverse] for bar in bars[end+1:next_start+1]) > origin:
            return []
    return sorted(runs)


def first_gap_from_range(bars, prediction, platform, launch, ranked):
    """Recognize a first gap when proposed prior releases remained range rebounds."""
    left, right, low, high = platform
    at = prediction['bar']
    if not (0 <= left < right < launch <= at < min(launch + 3, len(bars))):
        return []
    sign = 1 if prediction['direction'] == 'long' else -1
    edge = high if sign == 1 else -low
    favorable, adverse = ('High', 'Low') if sign == 1 else ('Low', 'High')
    closes = [sign * bar['Close'] for bar in bars[:at+1]]
    prior = bars[left:launch]
    outer = max(edge, max(sign * bar[favorable] for bar in prior))
    if (sign * bars[launch]['Open'] <= outer + EPSILON or max(closes[left:launch]) > edge + EPSILON
            or any(price <= edge + EPSILON for price in closes[launch:at+1])):
        return []

    runs = sorted({(start, end) for start, end, strength in ranked if strength > .5})
    for start, end in runs:
        if not left < start <= end < launch - 1:
            return []
        before = bars[left:start]
        ceiling = max(sign * bar[favorable] for bar in before)
        floor = min(sign * bar[adverse] for bar in before)
        if (max(closes[start:end+1]) > ceiling + EPSILON
                or not any(floor - EPSILON <= price <= ceiling + EPSILON for price in closes[end+1:launch])):
            return []
    return runs


def return_to_platform(bars, prediction, platform, launch, ranked):
    probes = failed_probes(bars, prediction, platform, launch, ranked)
    if probes or not platform:
        return probes
    runs = contained_release_runs(bars, prediction, platform, launch, ranked)
    if runs:
        return {'platform': list(platform), 'launch': launch, 'contained_runs': runs}
    rebounds = contained_release_runs(bars, prediction, platform, launch, ranked, below_band=True)
    if rebounds:
        return {'platform': list(platform), 'launch': launch, 'prelaunch_range_rebounds': rebounds}
    rebounds = first_gap_from_range(bars, prediction, platform, launch, ranked)
    return {'platform': list(platform), 'launch': launch, 'prior_range_rebounds': rebounds} if rebounds else None


def accepted_advance_after_deepest_retracement(bars, left, launch, side):
    """Keep an in-range release when a new price layer held after the deepest reset."""
    sign = 1 if side == 'long' else -1
    adverse = 'Low' if side == 'long' else 'High'
    trough = min(range(left, launch), key=lambda i: sign * bars[i][adverse])
    if trough == left:
        return False
    ceiling = max(sign * bar['Close'] for bar in bars[left:trough])
    accepted = False
    for index in range(trough + 2, launch):
        previous, current = bars[index-1], bars[index]
        close = sign * current['Close']
        if accepted and close <= ceiling + EPSILON:
            return True
        if (min(sign * previous['Close'], close) > ceiling + EPSILON
                and max(sign * previous['Open'], sign * current['Open']) > ceiling + EPSILON):
            accepted = True
    return False


def releases_before_structure(bars, side, platform, parent, launch, ranked):
    """Check for earlier-origin runs with no independent release in the active structure."""
    if not platform or not parent:
        return None
    left, right, low, high = platform
    if (left != parent[0] or not 0 <= left < right <= parent[1]
            or not right < launch < len(bars)
            or right - left + 1 < 90
            or not all(isfinite(price) for price in (low, high)) or not 0 < low <= high):
        return None
    runs = {(start, end) for start, end, strength in ranked if strength > .5}
    if not runs or any(not (0 <= start < left and start <= end < launch) for start, end in runs):
        return None
    sign = 1 if side == 'long' else -1
    edge = high if sign > 0 else -low
    if any(sign * bar['Close'] > edge + EPSILON for bar in bars[left:launch]):
        return None
    if accepted_advance_after_deepest_retracement(bars, left, launch, side):
        return None
    return {'platform': list(platform), 'launch': launch, 'older_structure_runs': sorted(runs)}


def rerate_prelaunch_rebounds(market, baseline, worker, fact):
    from scripts.v3_benchmark.modular_v5.facts import plain

    pred = baseline['prediction']
    upstream = {name: pred['grades'][name] for name in ('pt', 'lk')}
    sf_base = worker.ty.sf.base
    menu = worker.ty.engine.menu(market)
    unchanged = ('ty_observation', 'ty_reason', 'dn_reason')
    results = {}
    for letter in ('2nd', '1st'):
        forced = worker.deps.with_reference_letters(
            sf_base.model.bank, market, menu, pred, {**upstream, 'sf':letter})
        if not forced['effective']:
            return baseline
        reason = ('已识别的在先回升均返回同段原有价区。本次推进也尚未触及所评平台，'
                  '先行释放按 1st 复核。') if letter == '1st' else None
        observation = {**baseline['sf_observation'], 'sf':letter}
        if reason:
            observation['reason'] = reason
        frozen = {'input_sha':worker.deps.digest(market), 'prediction':forced['result'],
                  'sf_observation':observation, 'basis':baseline.get('basis') or {}}
        result = plain(worker.rate(market, frozen))
        expected = {**pred, 'grades':{**pred['grades'], 'sf':letter}}
        if result['prediction'] != expected or any(result.get(key) != baseline.get(key) for key in unchanged):
            return baseline
        results[letter] = result
    if results['2nd']['sf_observation'] != baseline['sf_observation']:
        return baseline
    revised = results['1st']
    return {**baseline, **{key:revised.get(key) for key in ('prediction','sf_observation',*unchanged)},
            'sf_basis':fact}


def candidate(market, baseline, worker, retained_platform):
    from scripts.v3_benchmark.modular_v5.facts import plain

    prediction, observation = baseline['prediction'], baseline['sf_observation']
    if not qualified(prediction, observation):
        return baseline
    sf = worker.ty.sf
    with worker.deps.threadpool_limits(limits=1):
        raw, ranked, launch = sf.base.read(market, prediction)
        if raw['sha'] != prediction['entry_sha']:
            raise ValueError('SF 封存前缀不一致')
        if type(launch) is not int or not 0 <= launch <= prediction['bar']:
            return baseline
        platform = (baseline.get('basis') or {}).get('pt_mark')
        fact = return_to_platform(market['bars'], prediction, platform, launch, ranked)
        if fact is None:
            context, spans, _, price = worker.ty.engine.observations(
                market, prediction['bar'], prediction['direction'])
            if worker.deps.digest(context.dataset) != prediction['entry_sha']:
                raise ValueError('SF 价带未绑定到本次收线')
            parent, band = spans['selected_structure'], price.facts.get('selected_band')
            if platform is None:
                if not parent:
                    return baseline
                precheck = [parent[0], min(parent[1], launch-1), *sorted(band)] if band else None
                earlier_run = any(score > .5 and start < parent[0] for start, _, score in ranked)
                if not (earlier_run or return_to_platform(market['bars'], prediction, precheck, launch, ranked)):
                    return baseline
                platform = retained_platform(worker, market, prediction)
                fact = return_to_platform(market['bars'], prediction, platform, launch, ranked)
            if fact is None:
                fact = releases_before_structure(market['bars'], prediction['direction'],
                                                 platform, parent, launch, ranked)
        if fact is None:
            return baseline
        if 'prelaunch_range_rebounds' in fact:
            return rerate_prelaunch_rebounds(market, baseline, worker, fact)

        menu = sf.model.engine.menu(market)
        try:
            qualified_prediction, gate = sf.base.gate(market, prediction, menu)
        except AssertionError as error:
            # The fixed-input gate can reject a PT override when its native DL veto applies.
            values = error.args[0] if len(error.args) == 1 else None
            if (isinstance(values, tuple) and len(values) == 2 and values[0] == values[1]
                    and isinstance(values[0], dict) and values[0].get('dl') == 'C'
                    and values[0].get('pt') == '不适用'):
                return baseline
            raise
        if gate['status'] != 'applied':
            return baseline

        frozen = dict(input_sha=worker.deps.digest(market), prediction=prediction,
                      sf_observation=observation, basis=baseline.get('basis') or {})
        control = plain(worker.rate(market, frozen))
        outputs = ('prediction','sf_observation','ty_observation','dn_reason')
        if any(control.get(k) != baseline.get(k) for k in outputs):
            return baseline

        if 'older_structure_runs' in fact:
            left, _, low, high = fact['platform']
            latest_start = max(start for start, _ in fact['older_structure_runs'])
            explanation = (f'在先推进最晚从 K{latest_start+1} 起于本次整理 K{left+1} 之前。'
                           f'整理开始后至 K{launch}，收盘未向评估方向越过 {low:.4f}–{high:.4f}，'
                           '同段未核到已完成的在先释放，按 1st 复核。')
        elif 'probes' in fact:
            points = '、'.join('K'+str(i+1) for i in fact['probes'])
            explanation = (f'{points}虽收过平台外沿，试探时仍碰回价带，随后重新收回区间内。'
                           f'K{launch+1}才由区间内发起本次穿越，按1st计算。')
        elif 'prior_range_rebounds' in fact:
            explanation = (f'在先推进均未收出各自起点之前的已见摆动范围，随后回到该范围。'
                           f'K{launch+1}才跳过本段原高低边并收在平台外侧，按 1st 复核。')
        else:
            explanation = (f'启动前的候选推进收盘均留在已选平台内，并回到先前的价格范围。'
                           f'K{launch+1}起的启动在K{prediction["bar"]+1}收出平台，按1st计算。')
        revised = {**frozen, 'prediction': qualified_prediction,
                   'sf_observation':{**observation, 'sf':'1st', 'reason':explanation}}
        result = plain(worker.rate(market, revised))
        new = result['prediction']
        if (any(new[k] != prediction[k] for k in ANCHOR)
                or any(new['grades'][key] != prediction['grades'][key] for key in ('dl','pt','lk'))
                or new['grades']['sf'] != '1st'):
            raise ValueError('SF 候选改变了已核定的上游输入')
        if 'older_structure_runs' in fact:
            _, _, low, high = fact['platform']
            sign = 1 if prediction['direction'] == 'long' else -1
            edge = high if sign > 0 else -low
            close = market['bars'][prediction['bar']]['Close']
            if sign * close <= edge + EPSILON:
                if any(new['grades'][dim] != prediction['grades'][dim] for dim in ('ty', 'dn')):
                    return baseline
                tail = result['ty_observation']
                if tail['launch'] == launch and new['grades']['dn'] not in QUALIFIED:
                    result['ty_observation'] = {**tail, 'launch_confirmed': False}
        return {**baseline, **{key:result.get(key) for key in (*outputs, 'ty_reason')},
                'sf_basis':fact}


def install(runtime, platform_worker):
    from functools import lru_cache
    import runpy

    retained_platform = runpy.run_path(platform_worker)['retained_platform']
    namespace = runtime['rate'].__globals__
    before = namespace['load_candidate']

    @lru_cache(maxsize=1)
    def load():
        baseline, digest = before()
        from 完整窗口介入 import upstream

        def evaluate(job):
            result = baseline(job)
            chart = job['chart']
            if not qualified(result['new']['prediction'], result['new']['sf_observation']):
                return result
            revised = candidate(chart, result['new'], upstream.clock.runtime(), retained_platform)
            return result if revised is result['new'] else {**result,'new':revised}
        return evaluate, digest
    namespace['load_candidate'] = load
