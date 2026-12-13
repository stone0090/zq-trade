"""Physical measurements extracted from the frozen development experiment."""

import numpy as np

FIT_KEYS = ('available', 'left_age', 'right_age', 'head_rel', 'left_centroid', 'right_centroid', 'left_range', 'right_range', 'left_to_right', 'shoulder_overlap', 'left_slope', 'right_slope', 'later_after_right', 'tail_keeps_right', 'tail_near_right', 'tail_range', 'head_below_rough_left', 'head_below_rough_right')

def evidence(market,left,right):
    if not market or left is None or right is None:
        return [0.]*len(FIT_KEYS)
    first,last=market["span"]
    head=market["head"]
    if head is None or not first<=left[0]<=left[1]<head<right[0]<=right[1]<=last:
        return [0.]*len(FIT_KEYS)
    tape=market["bars"][first:last+1]
    size=len(tape)
    sign=1 if market["side"]=="long" else -1
    mid=sign*np.array([(b["Open"]+b["Close"])/2 for b in tape])
    typical=float(np.median([b["High"]-b["Low"] for b in tape]))
    if typical<=0.:
        return [0.]*len(FIT_KEYS)
    mid=np.rint((mid-mid[0])/typical*1e8)/1e8
    level=np.quantile(mid,[.10,.90])
    scale=max(1.,level[1]-level[0])
    a,b=mid[left[0]-first:left[1]-first+1],mid[right[0]-first:right[1]-first+1]
    def summary(values):
        l,m,h=np.quantile(values,[.25,.5,.75])
        parts=np.array_split(values,2)
        change=float(np.median(parts[-1])-np.median(parts[0])) if len(values)>1 else 0.
        return l,m,h,change
    al,am,ah,ad=summary(a)
    bl,bm,bh,bd=summary(b)
    rest=mid[right[-1]-first+1:]
    span=max(1.,max(ah,bh)-min(al,bl))
    intersection=max(0.,min(ah,bh)-max(al,bl))/span
    h=mid[head-first]
    return list(map(float,[
        1.,len(a)/size,len(b)/size,(head-first)/size,(am-h)/scale,(bm-h)/scale,
        (ah-al)/scale,(bh-bl)/scale,(bm-am)/scale,intersection,ad/scale,bd/scale,
        len(rest)/size,np.mean(rest>=bl) if len(rest) else 1.,
        (mid[-1]-bm)/scale,np.ptp(rest)/scale if len(rest) else 0.,(al-h)/scale,(bl-h)/scale]))
