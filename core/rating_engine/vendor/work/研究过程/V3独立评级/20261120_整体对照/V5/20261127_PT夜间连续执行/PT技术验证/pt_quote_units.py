"""Independent PT module with canonical numeric units."""
from datetime import datetime
from math import isfinite

from pt_check import Context, digest, measure as measure_frozen, validate_bar

PRICE = ('Open','High','Low','Close')


def restore_prices(candidate, basis):
    return {**candidate,'center':candidate['center']*basis,
            'band':[point*basis for point in candidate['band']]}


def measure(value,include_candidates=False):
    if set(value)!={'market','at','direction','dl'}:
        raise ValueError('Expected market, at, direction and dl')
    m,at,side,dl = value['market'],value['at'],value['direction'],value['dl']
    if type(at)!=int or not 0<=at<len(m['bars']):
        raise ValueError('Invalid index for frozen cutoff')
    parent=dl.get('span')
    if set(dl)!={'grade','span'} or dl['grade'] not in ('S','C') or (
        parent is not None and (not isinstance(parent,list) or len(parent)!=2 or
                                any(type(i)!=int for i in parent))):
        raise ValueError('DL must contain a graded S/C and one explicit span')
    context=Context.freeze(m,at,side,parent)
    bars=context.dataset['bars']
    for row in bars:
        validate_bar(row)
    times=[datetime.fromisoformat(bar['time']) for bar in bars]
    try:
        increasing=all(a<b for a,b in zip(times,times[1:]))
    except TypeError as exc:
        raise ValueError('Inconsistent timestamps in one candle series') from exc
    if not increasing:
        raise ValueError('Closed-bar times must be strictly increasing')

    begin=parent[0] if parent else 0
    basis=max(abs(r[k]) for r in bars[begin:] for k in PRICE) or 1.
    transformed=list(bars[:begin])
    for b in bars[begin:]:
        # Canonicalize only at floating-point resolution, far below a market tick.
        transformed.append({**b,**{k:float(format(b[k]/basis,'.13g')) for k in PRICE}})
    raw_result=measure_frozen(dict(value,market={**m,'bars':transformed}),include_candidates)
    raw_result.update(input_sha=digest(context.dataset),algorithm='PT水平选线试验-报价尺度对齐')
    if raw_result['line_candidate'] is None:
        return raw_result
    raw_result['line_candidate']*=basis
    if not isfinite(raw_result['line_candidate']):
        raise ValueError('Unrepresentable price in module output')
    raw_result['evidence']=restore_prices(raw_result['evidence'],basis)
    if include_candidates:
        raw_result['candidate_pool']=[restore_prices(c,basis) for c in raw_result['candidate_pool']]
    return raw_result
