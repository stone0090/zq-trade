"""Measure close-confirmed returns to the eventual range from equal frozen inputs."""
from statistics import median
import numpy as np

FIELDS=('overlap','above','below','only_one_side','supported_roundtrips','first_arrival',
        'longest_outside','window_net_move','outside_depth','center_shift','entry_side_counts')


def facts(rows, start, mid, end):
    if not 0<=start<mid<=end<len(rows):
        raise ValueError('Need two possible starts, with one closed end')
    data=rows[start:end+1]
    first=mid-start
    o,h,l,c=np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in data]).T
    middle=(o+c)/2
    # The later candidate supplies the common scale, without using a reference
    # grade or reference PT band. Both halves then face these same two edges.
    lo,hi=map(float,np.quantile(middle[first:],[.25,.75]))
    typical=median(h[first:]-l[first:])
    if typical<=0 or hi-lo<=1e-12*max(abs(lo),abs(hi),1):
        return None
    unit=max((hi-lo)/2,typical)
    # A detached body has to live wholly outside the interquartile core.
    # A return has to close back in the core, across its same edge.
    up=np.minimum(o,c)>hi
    down=np.maximum(o,c)<lo
    inside=(c>=lo)&(c<=hi)
    spans=[]
    active=None
    latest_inside=None
    for i in range(len(data)):
        step=1 if up[i] else -1 if down[i] else 0
        if inside[i]:
            if active:
                sign,opened,origin=active
                spans.append((sign,opened,i,origin))
                active=None
            latest_inside=i
        elif step:
            if active is None:
                active=(step,i,latest_inside)
                latest_inside=None
            elif active[0]!=step:
                active=(step,i,None)
    further=[e for e in spans if e[3] is not None and e[3]<first and e[1]<first]
    active_phases={q[0] for q in further}
    crosses=[q for q in further if q[2]>=first]
    outside=[q for q in spans if q[1]<first]
    entry_sides={q[0] for q in outside}
    segment=middle[:first]
    largest=max((min(first,q[2])-q[1] for q in outside),default=0)
    out=dict(overlap=float(np.mean((np.maximum(o[:first],c[:first])>=lo) &
                                  (np.minimum(o[:first],c[:first])<=hi))),
             above=float(np.mean(up[:first])),below=float(np.mean(down[:first])),
             only_one_side=float(len(active_phases)==1),
             supported_roundtrips=min(len(further),4),
             first_arrival=min((q[2]/first for q in outside),default=1.),
             longest_outside=largest/first,
             window_net_move=abs(float(c[first-1]-o[0]))/unit,
             outside_depth=max(float(np.max(segment)-hi),float(lo-np.min(segment)),0.)/unit,
             center_shift=abs(float(np.median(segment)-(lo+hi)/2))/unit,
             entry_side_counts=float(len(entry_sides)))
    receipts=dict(start=start,late=mid,end=end,core=[lo,hi],unit=unit,
        completed_roundtrips=[[d,a+start,z+start,f+start] for d,a,z,f in further],
        crossing_cut=[[d,a+start,z+start,f+start] for d,a,z,f in crosses],
        direct_arrivals=[[d,a+start,z+start] for d,a,z,f in outside if f is None],
        measurements=out)
    return receipts


def vector(receipt, family):
    if family=='price_only':
        keys=('overlap','above','below','window_net_move','outside_depth','center_shift')
    elif family=='with_returns':
        keys=FIELDS
    else:
        raise ValueError('Unknown range evidence family')
    return [float(receipt['measurements'][k]) for k in keys]
