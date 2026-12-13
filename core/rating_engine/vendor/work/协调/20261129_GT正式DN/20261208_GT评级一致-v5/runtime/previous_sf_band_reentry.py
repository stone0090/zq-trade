"""SF: distinguish failed probes of the active PT edge from an earlier release."""
from math import isfinite

QUALIFIED = {'S', 'A', 'B'}
ANCHOR = ('bar', 'direction', 'entry_sha')
EPSILON = 1e-8


def qualified(prediction, observation):
    grades = prediction['grades']
    return (grades['dl'] == 'S' and grades['pt'] in QUALIFIED and grades['lk'] in QUALIFIED
            and grades['sf'] == observation['sf'] == '2nd'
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
        platform = (baseline.get('basis') or {}).get('pt_mark')
        if platform is None:
            context, spans, _, price = worker.ty.engine.observations(
                market, prediction['bar'], prediction['direction'])
            if worker.deps.digest(context.dataset) != prediction['entry_sha']:
                raise ValueError('SF 价带未绑定到本次收线')
            parent, band = spans['selected_structure'], price.facts.get('selected_band')
            if not parent or not band:
                return baseline
            precheck = [parent[0], launch-1, *sorted(band)]
            if not failed_probes(market['bars'], prediction, precheck, launch, ranked):
                return baseline
            platform = retained_platform(worker, market, prediction)
        fact = failed_probes(market['bars'], prediction, platform, launch, ranked)
        if fact is None:
            return baseline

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

        points = '、'.join('K'+str(i+1) for i in fact['probes'])
        explanation = (f'{points}虽收过平台外沿，试探时仍碰回价带，随后重新收回区间内。'
                       f'K{launch+1}才由区间内发起本次穿越，按1st计算。')
        revised = {**frozen, 'prediction': qualified_prediction,
                   'sf_observation':{**observation, 'sf':'1st', 'reason':explanation}}
        result = plain(worker.rate(market, revised))
        new = result['prediction']
        if (any(new[k] != prediction[k] for k in ANCHOR)
                or any(new['grades'][key] != prediction['grades'][key] for key in ('dl','pt','lk'))
                or new['grades']['sf'] != '1st'):
            raise ValueError('SF 候选改变了已核定的上游输入')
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
