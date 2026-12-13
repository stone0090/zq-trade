"""Collect equal-entry competing spans from training and manually established extra cases."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from 分歧窗口取证 import HERE, ROOT, WINDOWS, bounds

for name in ('缺口内新台','回区双侧','往返归属'):
    sys.path.insert(0,str(ROOT/('20261201_DL'+name)))
from 旧空档中的新成交 import arithmetic, read, test_cases
from 跨九十根的双边时序 import recent
from 往返证据 import confirmed_turns
from 分歧窗基准冷算 import cases

import numpy as np


def filled(chart,e,q,s):
    o,h,l,c=arithmetic(chart['bars'][:e+1],s).T
    unit=float(np.median((h-l)[q:]))
    if unit<=0:
        return None
    mid=(o+c)/2.
    anchor=mid[q]
    # two complete quote features, also see where the K90
    # path began/ended and where genuinely occupied later bars lie.
    pins={}
    for scale in (1.,2.,3.):
        start=max(0,q-40)
        t=[(i+start,float(v),d) for i,v,d in confirmed_turns(mid[start:],scale*unit)]
        prev=next((x for x in reversed(t) if x[0]<q),None)
        next_=next((x for x in t if x[0]>=q),None)
        if prev is None or next_ is None:
            continue
        a,b=prev,next_
        flow=1 if a[2]==-1 else -1
        span=abs(b[1]-a[1])/unit
        if b[2]==a[2]:
            continue
        width=(h-l)[q:e+1]
        dense_close=(mid>=anchor-unit)&(mid<=anchor+unit)&(c>=anchor-unit)&(c<=anchor+unit)
        future=np.arange(len(mid))>b[0]
        data=dict(start=int(a[0]),finish=int(b[0]),direction=flow,
                  age=int(q-a[0]),remaining=int(b[0]-q),distance=float(span),
                  traveled_before=float(flow*(anchor-a[1])/unit),
                  traveled_after=float(flow*(b[1]-anchor)/unit),
                  late_touch=float(dense_close[-18:].mean()),
                  late_gap=float((np.median(mid[-18:])-anchor)/unit),
                  settled_before=float(np.max(mid[max(0,q-9):q+1])-np.min(mid[max(0,q-9):q+1]))/unit,
                  new_closes=int(np.sum(dense_close&future)),
                  last_new_touch=int(np.max(np.where(dense_close)[0])))
        pins[str(scale)]=data
    return pins


def supplemental():
    baseline=read(HERE/'分歧窗基准冷算.json') if (HERE/'分歧窗基准冷算.json').exists() else None
    values={r['symbol']:r for r in baseline['rows']} if baseline else {}
    for r in cases():
        truth=r['reference']['grade']
        if truth is not None:
            yield dict(role='new-disagreement',id=r['prefix']['sha256'],chart=r['full'],truth=truth,
                       entry=(r['at'],r['side'],r['prefix']['sha256']),e=r['end'],
                       prior=values.get(r['symbol'],{}).get('fixed'))


def sources():
    for row in [*test_cases(),*recent(),*supplemental()]:
        if row['truth'] not in ('C','S'):
            continue
        a,s,stamp=row['entry']
        if row['e']<89:
            continue
        yield dict(row,at=a,side=s,end=row['e'],full=row['chart'],prefix=dict(sha256=stamp))


def inspect(r):
    facts=bounds(r)
    w=facts['counts']
    main,near=(w[key] for key in WINDOWS[:2])
    if main<=0 or near<=0 or (main>=90)==(near>=90):
        return None
    tags=filled(r['chart'],r['end'],r['end']-89,r['side'])
    if tags is None:
        return None
    keep={k:r[k] for k in ('id','role','at','side','end','truth','prior')}
    return keep|dict(symbol=r['chart']['symbol'],market=r['chart']['market'],
                     counts=w,lefts={k:v[0] for k,v in facts['intervals'].items() if v},
                     body=tags)


def main():
    dataset=list(sources())
    rows=[]
    n=Counter()
    with ProcessPoolExecutor(6) as pool:
        for r,x in zip(dataset,pool.map(inspect,dataset,chunksize=5),strict=True):
            n[r['role']+'/total']+=1
            if x:
                n[r['role']+'/disagree']+=1
                n[r['role']+'/'+r['truth']]+=1
                rows.append(x)
    state=dict(counts=dict(n),rows=rows,code_sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'同点训练及补证分歧.json').open('x') as f:
        json.dump(state,f,indent=2,allow_nan=False)
    print(dict(n),flush=True)
    print([(r['symbol'],r['truth'],r['prior']) for r in rows if r['role']=='new-disagreement'],flush=True)


if __name__=='__main__':
    main()
