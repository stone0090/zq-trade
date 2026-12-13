"""Shared PT market-window proposals and their fixed-entry grade application."""
from pathlib import Path


def make_routes(source, model):
    study = Path(__file__).resolve().parent.parent / 'PT持续目标'

    def replay(worker, request, deps, bank):
        return source(worker)['experiment'](request, deps, bank)

    same_window = '价带双边界/实际评档.py'
    early_window = '价带双边界/实际评档-早窗证据.py'

    def standard(worker, require=None, *, view=False):
        def apply(market, baseline, prior, reading, offer, deps, bank):
            packet = dict(published=baseline, incumbent=prior, old_reading=reading, offer=offer)
            if view:
                packet['view'] = offer['span']
            result = replay(worker, dict(market=market, baseline=packet), deps, bank)
            prediction = result['prediction']
            return prediction if require is None or prediction['grades']['pt'] == require else prior
        return apply

    def earlier_handoff(data, p, reading):
        if p['direction'] != 'long' or reading['features']['completed'] >= 3:
            return None
        same_range = source('早段端点归属/早窗取证.py')
        observe = source('../PT技术验证/pt_window_handoff.py')['measure']
        inputs = dict(market=data, at=p['bar'], direction=p['direction'],
                      dl=dict(grade=p['grades']['dl'], span=reading['prelaunch']))
        observed = observe(inputs)
        proof = observed['handoff']
        if not proof:
            return None
        start, end = proof['pt_observation_span']
        original = proof['original_DL_span'][0]
        facts = same_range['facts'](data['bars'][:p['bar']+1], start, original, end)
        if (same_range['closed_before_boundary'](facts)
                and same_range['compare'](model, {'evidence':facts}) is True):
            return dict(previous=p, proof=proof, replacement_band=observed['pt']['evidence']['band'])

    def apply_handoff(market, baseline, prior, reading, packet, deps, bank):
        return replay('../PT分档230/窗口实际复核/应用.py', dict(market=market, baseline=packet),
                      deps, bank)['prediction']

    def failed_recovery(data, p, reading):
        witness = source('穿越后恢复/开发验证.py')['witness']
        proof = witness(data['bars'][:p['bar']+1], p['direction'], reading)
        if proof and len(proof['old_reactions']) >= 3 and len(proof['new_reactions']) < 2:
            return proof

    def add_inward_touch(data, p, reading):
        left, right = reading['prelaunch']
        candles = data['bars'][left:right+1]
        shape = source('价带双边界/摆动独立提名.py')
        option = shape['select'](candles, p['direction'], reading['band'])['offered'].get('fill_missing_witness')
        if option and source('价带双边界/同对象补轮.py')['compatible'](
                candles, p['direction'], reading['band'], option) == 'same_object':
            return option

    def alternatives(worker):
        def find(data, p, reading):
            left, right = reading['prelaunch']
            return source(worker)['alternatives'](data['bars'][left:right+1], p['direction'], reading['band'])
        return find

    def consensus(market, baseline, prior, reading, offers, deps, bank):
        assert len(offers) == 2
        results = []
        for offer in offers:
            packet = dict(published=baseline, incumbent=prior, old_reading=reading, offer=offer)
            results.append(replay(same_window, dict(market=market, baseline=packet), deps, bank))
        if any(r['reason'] != 'measured' for r in results):
            return prior
        predictions = [r['prediction'] for r in results]
        grade, other = [p['grades']['pt'] for p in predictions]
        if grade != other or grade == prior['grades']['pt']:
            return prior
        nearest = min(range(2), key=lambda i: abs(sum(offers[i]['band'])-sum(reading['band'])))
        return predictions[nearest]

    def no_full_retests(data, p, reading):
        return not source('同带完整试价/开发取证.py')['measure'](data, p, reading)

    def earlier_trials(data, p, reading):
        if not no_full_retests(data, p, reading):
            return None
        route = source('窗口主动回溯/实际分档.py')
        options, _, _ = route['market']['choices'](data, p, reading, model)
        return route['choose'](data, p['direction'], reading, options)

    def crossed_quote(data, p, reading):
        if no_full_retests(data, p, reading):
            return source('影线共价/实际外沿/穿价选择.py')['propose'](data,p,reading,model)

    def apply_crossed(market, baseline, prior, reading, offer, deps, bank):
        worker = same_window if offer['arm'] == 'current' else early_window
        return standard(worker, view=True)(market, baseline, prior, reading, offer, deps, bank)

    def earlier_cross(data,p,reading):
        return source('较早已确认的实际穿价/开发取证.py')['propose'](data,p,reading,model)

    def apply_membership(market, baseline, prior, reading, offer, deps, bank):
        packet = dict(published=baseline, incumbent=prior, reading=reading, offer=offer)
        return replay('低位试探与原平台/实际入口归属.py',
                      dict(market=market, baseline=packet), deps, bank)['prediction']

    def dynamic(worker):
        def apply(market, baseline, prior, reading, proof, deps, bank):
            offer = proof.get('offer',proof)
            packet = dict(published=baseline, incumbent=prior, old_reading=reading,
                          offer=offer, view=offer['span'])
            if 'proof' in proof:
                packet['proof'] = proof['proof']
            result = replay(worker, dict(market=market, baseline=packet), deps, bank)
            return result['prediction'] if result['adopted'] else prior
        return apply

    return dict(
        earlier_handoff=(earlier_handoff, apply_handoff),
        failed_recovery=failed_recovery,
        add_inward_touch=(add_inward_touch, standard(same_window)),
        reaction_centers=(alternatives('同轮价带裁决/相同试价提名.py'), consensus),
        reaction_trade_range=(alternatives('同轮价带扩展/有效域.py'), consensus),
        earlier_trials=(earlier_trials, standard(early_window, view=True)),
        crossed_quote=(crossed_quote, apply_crossed),
        smaller_inner_touch=(source('只移触价内沿/开发取证.py')['find'], standard(same_window, 'A')),
        earlier_cross=(earlier_cross, standard(early_window, 'A', view=True)),
        retain_original_range=(source('低位试探与原平台/开发取证.py')['offer'], apply_membership),
        retained_same_quote_across_window=dynamic('实证价带分档消融/同价跨窗实际门禁.py'),
        short_window_membership=dynamic('短窗同段共价/同段归属实际门禁.py'),
    )
