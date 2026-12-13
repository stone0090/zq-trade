"""Describe whether the last swing bounds belong to the same earlier price layer."""
import numpy as np

from scripts.v3_benchmark.v3_entry_events import measure_entry


def signature(bars, at, side):
    """Return counts and prior/current transition measures using only the entry prefix."""
    prefix=bars[:at+1]
    if len(prefix)<97:
        return None
    begin=len(prefix)-int(measure_entry(prefix,side)['proposal_bars'])
    if begin<91:
        return None
    values=np.array([[bar[k] for bar in prefix[:begin]] for k in ('High','Low','Close','Volume')])
    h,l,c,v=values
    prev=np.r_[c[0],c[:-1]]
    tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    unit=float(np.median(tr[-32:]))
    if unit<=0:
        return None
    out=[]
    for size in (12,24,48):
        lo, middle, hi = np.quantile(c[-size:], [.15,.5,.85])
        width=max(hi-lo,unit)
        # Both boundaries and the closing-price distribution are tracked.
        for distance in (24,48,72,90):
            end=begin-distance
            if end<6:
                out.extend([0.0]*7)
                continue
            left=max(0,end-size)
            oldlo, oldmid, oldhi = np.quantile(c[left:end],[.15,.5,.85])
            inside=(hi>=c[left:end])&(c[left:end]>=lo)
            weights=v[left:end]
            out.extend(((oldlo-lo)/width,(oldhi-hi)/width,(oldmid-middle)/width,
                        np.mean(inside),float(np.average(inside,weights=weights)) if weights.sum()>0 else 0.,
                        max(lo-oldhi,oldlo-hi)/width,
                        min(hi-oldlo,oldhi-lo)/width))
        for distance in (32,64,90):
            end=begin-distance
            early=c[max(0,end-6):min(begin,end+7)]
            if not len(early):
                out.extend([0.,0.])
                continue
            center=float(np.mean(early))
            out.extend((max(center-hi,lo-center)/width,
                        np.mean((early>=lo)&(early<=hi))))
        previous=c[max(0,begin-120):begin-size]
        full=np.r_[previous,c[-size:]]
        side_hits=np.where(full<lo,-1,np.where(full>hi,1,0))
        turns=np.flatnonzero(np.diff(side_hits)!=0)
        out.extend((float(len(turns))/len(full),
                    (hi-lo)/unit, np.mean(np.abs(np.diff(c[-size:])))/unit))
    v=np.asarray(out,dtype=float)
    return np.sign(v)*np.log1p(np.abs(v))
