"""Market-only entry for ranking the independently measured PT band."""
from statistics import median

import numpy as np

from pt_horizontal_line import analyze


def pick(context):
    observed = analyze(context)
    if observed.status != 'measured':
        return observed,None
    options = observed.facts['shared_nomination']['pool']
    unit = observed.facts['unit']
    side = 1 if context.side == 'long' else -1
    start,end = context.parent
    bars = context.dataset['bars']
    key = 'High' if side == 1 else 'Low'
    upper = [side*bar[key] for bar in bars[start:end+1]]
    prior_close = bars[end]['Close']*side
    final_close = bars[context.at]['Close']*side
    terminal_level = float(np.quantile(upper,.95))

    def rank(candidate):
        center = side*candidate['center']
        ceiling = max(side*v for v in candidate['band'])
        crossed = end<context.at and prior_close<=ceiling<final_close
        near = crossed or prior_close<=center<=terminal_level
        prices = [upper[visit['peak']-start] for visit in candidate['accepted']]
        mismatch = abs((median(prices)-center)/unit) if prices else float('inf')
        return (candidate['eligible'],near,center,-mismatch)

    return observed,max(options,key=rank)

