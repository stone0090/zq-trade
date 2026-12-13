from math import isclose
from statistics import median

PASSING={'S','A','B'}

def propose(market, current, frame):
    g=current['grades']
    if (g['dl']!='S' or g['sf']!='2nd' or g['ty'] not in PASSING
            or g['pt'] not in PASSING or g['lk'] not in PASSING):
        return None
    launch=frame['launch']
    if not 40<=launch<=current['bar']:
        return None
    bars=market['bars']
    prior=bars[launch-40:launch-8]
    typical=median(b['High']-b['Low'] for b in prior)
    tail=bars[launch-4:launch]
    bodies=[abs(b['Close']-b['Open']) for b in tail]
    if not typical or bodies[0]<typical or bodies[0]<=max(bodies[1:]):
        return None
    return dict(ty='C',launch=launch,excluded=launch-4,
                candidate=[launch-4,launch-1],remaining=[launch-3,launch-1],
                excluded_body=bodies[0],previous_typical_range=typical)
