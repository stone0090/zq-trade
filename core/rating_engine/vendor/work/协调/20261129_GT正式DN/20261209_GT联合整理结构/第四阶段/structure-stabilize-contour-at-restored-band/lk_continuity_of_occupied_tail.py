"""Determine whether the final completed candle changes the observed contour."""

from statistics import median


def same_confirmed_contour(bars, parent, occupancy):
    from pandas import DataFrame
    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    first,last = parent
    if not 0 <= first < last-89 < last < len(bars):
        return None
    current = bars[last]
    past = bars[last-6:last]
    prior_low, prior_high = min(r['Low'] for r in past),max(r['High'] for r in past)
    if not prior_low<=current['Low']<=current['High']<=prior_high:
        return None
    low,high = occupancy['shared_area']
    actual = [price for i in (last-1,last) for price in (bars[i]['Open'],bars[i]['Close'])]
    if not all(low<=v<=high for v in actual):
        return None
    typical = median(r['High']-r['Low'] for r in bars[last-24:last])
    if not 0<=abs(current['Close']-current['Open'])<typical:
        return None
    current_frame = DataFrame(bars[:last+1])
    previous_frame = current_frame.iloc[:-1]
    checks = []
    for scale in SCALES[-2:]:
        old,new = ([(i,role) for i,role,confirmed in confirmed_swings(f,scale)[0] if i>=first]
                   for f in (previous_frame,current_frame))
        if len(old)<3 or old!=new:
            return None
        checks.append({'scale':scale,'confirmed_turns_k':[i+1 for i,_ in new]})
    return {'last_k':last+1,'prior_equivalent_k':last,'whole_candle_inside_prior_range':[prior_low,prior_high],
            'earlier_price_region':[low,high],'unchanged_turns':checks}
