"""Propose an independent, newly formed, short balance that has already released."""
from statistics import median

from short_balance_grade import short_balance


def candidates(bars, incumbent, raw_pool):
    terminal = len(bars)-1
    candidates = []
    for at, side, *_ in raw_pool:
        if (at, side) == incumbent or at < terminal-24 or at == terminal:
            continue
        if at < incumbent[0] and side == incumbent[1]:
            continue
        sign = 1 if side=='long' else -1
        c = sign*bars[at]['Close']
        o = sign*bars[at]['Open']
        p = sign*bars[at-1]['Close']
        unit = median(b['High']-b['Low'] for b in bars[at-32:at])
        close = [sign*b['Close'] for b in bars[at+1:]]
        if unit <= 0 or c<=o or c-p<unit or close[-1]<p:
            continue
        proof = short_balance(bars, at, side)
        if not proof:
            continue
        if any(max(a,b)<min(o,p) for a,b in zip(close,close[1:])):
            continue
        candidates.append(dict(at=at, side=side, distance=(c-p)/unit, proof=proof))
    return candidates


def choose(bars, incumbent, grade, raw_pool):
    if grade != 'C':
        return incumbent, {}
    # Preserve an established opportunity. The replacement needs its own
    # settled price region built after the old launch, or an already held
    # opposite departure while the incumbent is only a terminal observation.
    candidates_in_scope = []
    for q in candidates(bars, incumbent, raw_pool):
        if q['side'] == incumbent[1]:
            ages = [v['age'] for v in q['proof']['displacement']]
            if sum(age < q['at'] - incumbent[0] for age in ages) < 2:
                continue
        elif incumbent[0] != len(bars)-1:
            continue
        candidates_in_scope.append(q)
    if len(candidates_in_scope) != 1:
        return incumbent, {}
    q = candidates_in_scope[0]
    return (q['at'],q['side']),q
