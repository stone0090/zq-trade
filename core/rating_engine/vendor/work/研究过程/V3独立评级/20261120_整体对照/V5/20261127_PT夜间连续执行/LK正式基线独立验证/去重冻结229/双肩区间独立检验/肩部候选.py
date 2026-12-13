"""Generate stand-alone shoulder proposals on either side of a frozen market head."""
from math import ceil, sqrt

import numpy as np

FEATURES=("age","gap_head","gap_edge","above_head","center_offset","relative_width","half_shift",
          "net_over_path","early_width","late_width","late_edge","tail_penetration","relative_mad",
          "median_crossings","head_distance_over_age")


def iou(a,b):
    if a is None or b is None:
        return 0.
    overlap=max(0,min(a[1],b[1])-max(a[0],b[0])+1)
    return overlap/(a[1]-a[0]+b[1]-b[0]+2-overlap)


def candidate_spans(start,end,head,cuts,side):
    if side=="left":
        left,right=start,head-1
    else:
        left,right=head+1,end
    size=end-start+1
    minimum=max(5,ceil(sqrt(size)/2))
    if right-left+1<minimum:
        return []
    step=max(1,minimum//2)
    boundaries=sorted({left,right+1}|{int(x) for x in cuts if left<=x<=right+1}|
                      set(range(left,right+1,step))|set(range(right,left-1,-step)))
    result=[]
    for a_pos,a in enumerate(boundaries[:-1]):
        for b in boundaries[a_pos+1:]:
            if b-a>=minimum:
                result.append((a,b-1))
    return result


def generate(bars,span,head,direction,levels):
    first,last=span
    if head is None or not first<head<last:
        return {}
    body=np.asarray([[bar["Open"],bar["Close"]] for bar in bars[first:last+1]])
    median_range=float(np.median([v["High"]-v["Low"] for v in bars[first:last+1]]))
    if median_range<=0.:
        return {}
    sign=1 if direction=="long" else -1
    values=np.rint(sign*(body-body[0,0])/median_range*1e8)/1e8
    mid=values.mean(axis=1)
    n=len(mid)
    whole=float(np.quantile(mid,.90)-np.quantile(mid,.10))
    scale=max(1.,whole)
    pivot=float(mid[head-first])
    cuts={i for a,b in levels for i in (a,b+1)}
    result={}
    for role in ("left","right"):
        spans=candidate_spans(first,last,head,cuts,role)
        if not spans:
            continue
        phase=mid[:head-first] if role=="left" else mid[head-first+1:]
        center=float(np.median(phase))
        rows=[]
        for a,b in spans:
            seq=mid[a-first:b-first+1]
            prices=values[a-first:b-first+1]
            l,m,u=np.quantile(seq,[.25,.50,.75])
            front,back=np.array_split(seq,2)
            p=float(np.median(front))
            q=float(np.median(back))
            travel=float(np.abs(np.diff(seq)).sum())
            distance=abs((b if role=="left" else a)-head)
            edge=abs(a-first) if role=="left" else abs(last-b)
            up=(prices[:,0]<m)&(prices[:,1]>=m)
            down=(prices[:,0]>=m)&(prices[:,1]<m)
            size=len(seq)
            sample=[size/n,distance/n,edge/n,(m-pivot)/scale,(m-center)/scale,(u-l)/scale,
                    (q-p)/scale, (seq[-1]-seq[0])/max(1.,travel),
                    float(np.ptp(front))/scale,float(np.ptp(back))/scale,(seq[-1]-m)/scale,
                    float(np.mean(seq>=m)),float(np.median(np.abs(seq-m)))/scale,
                    float(min(up.sum(),down.sum()))/size,distance/size]
            rows.append((a,b,np.asarray(sample,dtype=float)))
        result[role]=rows
    return result
