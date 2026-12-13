from math import isclose
from statistics import median

def physical(bars,a,b):
    if a<32 or b-a+1<4:
        return None
    area=bars[a:b+1]
    local=bars[a-32:a]
    ordinary_body=median(abs(r['Open']-r['Close']) for r in local)
    standard_wick=median(r['High']-r['Low'] for r in local)
    bodies=[q[k] for q in area for k in ('Open','Close')]
    lo,hi=min(bodies),max(bodies)
    if not 0<ordinary_body or hi-lo>standard_wick:
        return None
    eps=1e-9*max(hi,1.)
    top=[a+i for i,q in enumerate(area) if q['High']-hi>=ordinary_body-eps]
    below=[a+i for i,q in enumerate(area) if lo-q['Low']>=ordinary_body-eps]
    if not any(x!=y for x in top for y in below):
        return None
    return dict(open_close=[lo,hi],normal_body=ordinary_body,normal_range=standard_wick,
                upper_excursions=top,lower_excursions=below)
