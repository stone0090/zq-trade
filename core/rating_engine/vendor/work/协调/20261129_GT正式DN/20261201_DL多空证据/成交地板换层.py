"""Check an actual shift of the outer traded-price boundary after a departure."""
from statistics import median


def evidence(bars, observation):
    labels=observation.get('both_endpoints')
    if not labels:
        return None
    query,end,first=observation['query'],observation['end'],labels['start']
    start=max(0,query-16)
    resumed=labels['points'][-1]+1
    if not (start<=query<first<resumed<=end):
        return None
    side=labels['side']
    early=bars[start:first]
    recent=bars[resumed:end+1]
    unit=median(b['High']-b['Low'] for b in bars[query:end+1])
    if unit<=0:
        return None
    key='High' if side==1 else 'Low'
    outer=max(side*b[key] for b in early)
    body=max(side*(b['Open']+b['Close'])/2 for b in early)
    new_outer=max(side*b[key] for b in recent)
    paid=[side*(b['Open']+b['Close'])/2 for b in recent]
    closes=[side*b['Close'] for b in recent]
    separated=(new_outer-outer>=2*unit and max(paid)-body>=2*unit
               and any(min(x,y)>=body+2*unit for x,y in zip(closes,closes[1:])))
    return {'old':[start,first-1],'new':[resumed,end],'direction':side,'unit':unit,
            'outer_move':(new_outer-outer)/unit,'body_move':(max(paid)-body)/unit,
            'separated':separated}
