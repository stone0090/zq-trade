"""Observe fixed-band PT tests as each market candle closes."""
from math import isfinite


def measure(rows, band, unit):
    inner, outer = band
    if not all(isfinite(v) for v in (inner, outer, unit)) or inner > outer or unit <= 0:
        raise ValueError('Expected a finite ordered band and a positive quote scale')
    eps = max(unit * 1e-8, 1e-12)
    center = (inner + outer) / 2
    state = None
    tests = []
    releases = []
    touch = None
    era = 0
    outside_count = 0
    streak_start = None
    wholly_outside = False
    sealed_streak = False

    for index, bar in enumerate(rows):
        opening, high, low, closing = (bar[k] for k in ('Open', 'High', 'Low', 'Close'))
        exterior = low > outer + eps
        interior = high < inner - eps
        closes_beyond = closing > outer + eps
        hits = high >= inner - eps and low <= outer + eps

        if closes_beyond:
            if outside_count == 0:
                streak_start = index
            outside_count += 1
            wholly_outside = wholly_outside or exterior
        else:
            outside_count = 0
            wholly_outside = False
            sealed_streak = False

        if hits:
            if touch is None:
                arrives_inside = opening <= outer + eps and (
                    state == 'inside' or (state is None and opening < inner - eps))
                touch = dict(first=index, era=era, arrives_inside=arrives_inside,
                             rejected=False, contacts=[], peak=None)
            touch['contacts'].append(index)
            touch['rejected'] = touch['rejected'] or closes_beyond
            peak = touch['peak']
            if opening <= outer + eps and not closes_beyond and (peak is None or high > rows[peak]['High']):
                touch['peak'] = index
        if exterior:
            state = 'outside'
            if touch is not None:
                touch['rejected'] = True
        elif interior:
            state = 'inside'

        if outside_count >= 2 and wholly_outside and not sealed_streak:
            era += 1
            releases.append(dict(start=streak_start, confirmed=index, era=era))
            sealed_streak = True
            touch = None
            continue
        if not interior or touch is None:
            continue

        last = rows[touch['contacts'][-1]]
        deep = high < inner - unit * .5 + eps and closing <= center - 2 * unit + eps
        body_retreat = closing < min(last['Open'], last['Close']) - eps and closing < opening - eps
        if not (deep or body_retreat):
            continue
        if touch['arrives_inside'] and not touch['rejected'] and touch['peak'] is not None:
            tests.append(dict(first=touch['first'], peak=touch['peak'], contacts=touch['contacts'],
                              away=index, era=touch['era'],
                              departure='volatility' if deep else 'confirmed_body_retreat'))
        touch = None

    return dict(standard=tests, releases=releases, pending=touch, final_era=era)
