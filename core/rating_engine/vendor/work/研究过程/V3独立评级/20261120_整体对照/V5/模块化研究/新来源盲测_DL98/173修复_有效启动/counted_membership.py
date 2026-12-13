"""Measure whether one prior candle belongs to the price range active at entry."""
import numpy as np


def at_position(bars, end, query, side):
    if not 16<=query<=end-4:
        return None
    sign=1 if side=='long' else -1
    h,l,c=np.asarray([[sign*b[k] for b in bars[:end+1]] for k in
                      ('High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    prev=np.r_[c[0],c[:-1]]
    tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    unit=max(float(np.median(tr[-32:])),1e-12)
    out=[]
    for n in (8,16,32):
        a=max(0,end+1-n)
        upper,center,lower=np.quantile(c[a:],[.85,.5,.15])
        width=max(upper-lower,unit)
        pre=c[max(0,query-n):query]
        post=c[query:min(end+1,query+n)]
        left,right=np.quantile(pre,[.2,.8]),np.quantile(post,[.2,.8])
        out.extend(((left[0]-lower)/width,(left[1]-upper)/width,
                    (right[0]-lower)/width,(right[1]-upper)/width,
                    (right.mean()-left.mean())/width,
                    np.mean((pre>=lower)&(pre<=upper)),
                    np.mean((post>=lower)&(post<=upper)),
                    (c[query]-center)/width, (max(h[query:min(end+1,query+n)])-upper)/width,
                    (min(l[query:min(end+1,query+n)])-lower)/width))
        for portion in (c[query:end+1],post,pre):
            movements=np.diff(portion)
            total=max(unit,sum(abs(movements)))
            crossings=np.count_nonzero((portion[:-1]>=center)!=(portion[1:]>=center))
            out.extend(((portion[-1]-portion[0])/total,
                        crossings/max(1,len(portion)-1),
                        np.mean((portion>=lower)&(portion<=upper))))
    elapsed=end-query+1
    out.extend((np.log1p(elapsed),np.log1p((h[query]-l[query])/unit)))
    values=np.asarray(out)
    return np.sign(values)*np.log1p(np.abs(values))
