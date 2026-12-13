"""Observe the price and time interval used by the accepted PT decision."""
from dataclasses import replace
from math import isfinite


def observe(worker):
    facts = {}
    extract = worker.extract

    def initial(request, deps, bank):
        result = extract(request, deps, bank)
        facts['native'] = result['reading']
        facts['base_grades'] = request['baseline']['grades']
        return result

    def watch(rule):
        def check(data, prediction, reading):
            proof = rule.check(data, prediction, reading)
            if proof:
                facts[rule.name] = (proof, reading)
            return proof
        return replace(rule, check=check)

    worker.extract = initial
    worker.rules = [watch(r) for r in worker.rules]
    return facts


def location(route, proof, reading):
    if route == 'earlier_handoff':
        return proof['proof']['pt_observation_span'], proof['replacement_band']
    if route in {'reaction_centers', 'reaction_trade_range'}:
        band = min(proof, key=lambda p: abs(sum(p['band']) - sum(reading['band'])))['band']
        return reading['prelaunch'], band
    if route in {'earlier_trials', 'crossed_quote', 'earlier_cross',
                 'short_window_membership', 'retained_same_quote_across_window'}:
        option = proof.get('offer', proof)
        return option['span'], option['band']
    if route in {'add_inward_touch', 'smaller_inner_touch'}:
        return reading['prelaunch'], proof['band']
    if route == 'inner_level_three_deep_retests':
        selected = proof['selected']['line']
        return proof['window'], [selected['quote'], selected['quote']] if 'quote' in selected else None
    if reading:
        return reading['prelaunch'], reading['band']
    return None, None


def presentation(result, facts):
    route = result['rule']
    prediction = result['prediction']
    prior = facts.get('base_grades', {})
    answer = dict(changed_dimensions=[d for d, grade in prediction['grades'].items() if grade != prior.get(d)])
    if route == 'published' or prediction['grades']['pt'] not in {'S', 'A', 'B'}:
        return answer
    proof, reading = facts.get(route, ({}, facts.get('native')))
    span, band = location(route, proof, reading)
    if not span or not band or len(span) != 2 or len(band) != 2:
        return answer
    a, b = span
    if not (type(a) is int and type(b) is int and 0 <= a <= b < prediction['bar']):
        return answer
    lo, hi = sorted(float(v) for v in band)
    if not isfinite(lo) or not isfinite(hi):
        return answer
    answer['pt_mark'] = [a, b, lo, hi]
    answer['pt_line'] = f'平台复核价带 {lo:.6g}–{hi:.6g}，观察区间 K{a+1}–K{b+1}。'
    return answer
