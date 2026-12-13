"""Measure freshness of the complete price range supporting a launch."""
import numpy as np

from scripts.v3_benchmark.v3_entry_events import measure_entry


def excursions(states):
    starts=np.r_[0,np.flatnonzero(states[1:]!=states[:-1])+1]
    stops=np.r_[starts[1:],len(states)]
    return [(int(a),int(b),int(states[a])) for a,b in zip(starts,stops)]


def signature(bars,at,side):
    """Count price-area visits and continuous separations inside the visible prefix."""
    if at<100:
        return None
    prefix=bars[:at+1]
    end=at+1-int(measure_entry(prefix,side)['proposal_bars'])
    if end<90:
        return None
    s=1 if side=='long' else -1
    o,h,l,c,v=np.array([[s*b['Open'],s*b['High' if s==1 else 'Low'],
                         s*b['Low' if s==1 else 'High'],s*b['Close'],b['Volume']] for b in prefix]).T
    last=end-1
    unit=float(np.median(h[end-32:end]-l[end-32:end]))
    if unit<=0:
        return None
    start=max(0,end-180)
    closes=c[start:end]
    volume=v[start:end]
    density=[]
    for size in (6,12,24,48):
        # A single long wick is not an old traded price layer.
        lo,hi=np.quantile(closes[-size:],[.1,.9])
        spread=max(hi-lo,unit)
        for expand in (.25,1.):
            floor,cap=lo-expand*unit,hi+expand*unit
            state=np.where(closes<floor,-1,np.where(closes>cap,1,0))
            for span in (45,90,135):
                walk=state[-span:]
                runs=excursions(walk)
                established=[(a,b) for a,b,d in runs if d!=0 and b-a>=3]
                own=(walk==0)
                amount=volume[-span:]
                totals=amount.sum()
                last_out=established[-1][1] if established else 0
                largest=max((b-a for a,b in established),default=0)
                density.extend((np.mean(own),amount[own].sum()/totals if totals else 0.,
                                largest/len(walk),(len(walk)-last_out)/len(walk),
                                len(established)/len(walk),
                                np.count_nonzero(np.diff(walk))/len(walk)))
            # Confirm whether both the recent support and resistance moved
            # together, or only became wider while still overlapping.
            for ago in (32,64,89):
                b=end-ago
                a=max(0,b-size)
                p,q=np.quantile(c[a:b],[.1,.9])
                d1,d2=(p-lo)/spread,(q-hi)/spread
                density.extend((d1,d2,min(abs(d1),abs(d2)) if d1*d2>0 else 0.))
        # The breakout itself helps identify whether a newly occupied band
        # arose immediately before it or the bar traversed a wider old range.
        density.extend(((c[at]-hi)/spread,(o[at]-lo)/spread,(c[last]-hi)/spread))
    data=np.asarray(density)
    return np.sign(data)*np.log1p(abs(data))
