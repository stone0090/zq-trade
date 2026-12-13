from math import isclose
from statistics import median

READY={'A','S','B'}

def proposal(m,p,reported):
    g=p['grades']
    if (g['dl']!='S' or any(g[k] not in READY for k in ('pt','lk'))
            or g['sf'] not in ('1st','2nd') or reported['ty'] not in READY
            or reported['span'] is None or reported['launch'] is None):
        return None
    left,right=reported['span']
    launch=reported['launch']
    if launch!=right+2:
        return None
    sign=1 if p['direction']=='long' else -1
    bars=m['bars']
    interval=bars[left:right+1]
    old_floor=min(sign*bar[k] for bar in interval for k in ('Open','Close'))
    gap=bars[right+1]
    o,c=(sign*gap[k] for k in ('Open','Close'))
    if not c<o<=old_floor:
        return None
    # Confirm the close and the adverse-side extreme also left the old wick band.
    extreme=min(sign*b['Low' if sign==1 else 'High'] for b in interval)
    if not c<extreme:
        return None
    return dict(tail=[left,right],gap=right+1,old_floor=old_floor,low_edge=extreme,
                outside_open=o,outside_close=c,launch_assumption=launch,ty='C')
