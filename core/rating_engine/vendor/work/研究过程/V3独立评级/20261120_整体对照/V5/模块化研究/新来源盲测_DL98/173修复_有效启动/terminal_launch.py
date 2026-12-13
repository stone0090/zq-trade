"""Identify a held release from a recent completed range on either side."""
from dataclasses import asdict, dataclass
from statistics import median

import numpy as np


@dataclass(frozen=True)
class Launch:
    time: int
    side: str
    level: float
    lengths: tuple[int,...]
    cleared: float
    end_margin: float
    drive: float


def launch_at(bars,t,side):
    if t<32:
        return None
    s=1 if side=='long' else -1
    h,l,c,o=np.array([[s*b[k] for b in bars] for k in ('High' if s==1 else 'Low',
                          'Low' if s==1 else 'High','Close','Open')])
    unit=median(h[t-32:t]-l[t-32:t])
    travel=c[t]-c[t-1]
    if unit<=0 or travel<unit or c[t]<=o[t]:
        return None
    outputs=[]
    for length in (5,9,18):
        a=t-length
        edge=float(max(h[a:t]))
        floor=float(min(l[a:t]))
        width=edge-floor
        if width<=0 or c[t]<=edge or np.any(c[t:]<=edge):
            continue
        # Demand a definite prior return toward the edge. Moving directly
        # through it from a rising slope alone is not a settled range.
        peak=int(np.argmax(h[a:t]))
        if peak==length-1 or min(l[a+peak+1:t])>edge-unit*.5:
            continue
        if max(h[a: a+peak],default=floor)<edge-unit:
            continue
        if c[t]-edge<unit*.25 and l[t]<=edge:
            continue
        outputs.append((length,edge))
    if not outputs:
        return None
    mark=max(edge for _,edge in outputs)
    return Launch(t,side,s*mark,tuple(length for length,_ in outputs),float((c[t]-mark)/unit),
                  float((min(c[t:])-mark)/unit),float(travel/unit))


def propose(bars,candidates,incumbent):
    t,side=incumbent
    cutoff=len(bars)-1
    if t!=cutoff or launch_at(bars,t,side) is not None:
        return incumbent,{}
    results=[v for at,s in candidates if cutoff-9<=at<cutoff
             and (v:=launch_at(bars,at,s)) is not None]
    if not results:
        return incumbent,{}
    directions={v.side for v in results}
    if len(directions)!=1:
        return incumbent,{}
    leader=max(results,key=lambda v:(len(v.lengths),v.cleared,v.end_margin,v.drive,-v.time))
    return (leader.time,leader.side),{'terminal_launch':asdict(leader)}
