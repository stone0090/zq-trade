"""Test late returns to the 90th candle's price after an independently completed move."""
from collections import Counter
import json

import numpy as np

from 连续成交层的上界 import HERE,from_development,from_supplementary
from 价格复现的起点排序 import read


def witness(bars,end):
    q=end-89
    if q<16:
        return {}
    x=np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in bars[:end+1]],dtype=float)
    o,h,l,c=x.T
    unit=np.median((h-l)[-90:])
    if not unit>0:
        return {}
    proofs={}
    for side in (1,-1):
        # Oriented toward the last move away from the old area.
        hi,lo=(h,l) if side==1 else (-l,-h)
        p=side*(o+c)*.5
        z=c*side
        for cut in range(q+9,end-9):
            before=p[cut-7:cut]
            early=p[q:cut-7]
            if len(early)<3:
                continue
            x0=float(np.median(before))
            xq=float(np.median(p[q:q+3]))
            if xq-x0<3*unit:
                continue
            if (x0-np.min(before))>1.5*unit:
                continue
            # A genuine earlier move first owned a substantially different
            # price, even if the final window later reclaimed the exact q price.
            if np.count_nonzero(before<=xq-2*unit)<5:
                continue
            edge=float(np.max(hi[cut-7:cut]))
            gap=float(lo[cut]-hi[cut-1])
            old_low=float(np.quantile(lo[cut-7:cut],.8))
            if gap<unit/2 or lo[cut]-old_low<unit/2:
                continue
            new_low=lo[cut:]
            if min(new_low)<=old_low:
                continue
            if min(p[cut:])-edge<unit/2:
                continue
            own=dict(q=q,cut=cut,end=end,side=side,old_edge=old_low,base=x0,
                     at90=float(p[q]),gap=gap,new_floor=float(min(new_low)),unit=float(unit),
                     actual_reentry=bool(np.any((p[cut:]>=p[q]-unit/2)&(p[cut:]<=p[q]+unit/2))))
            proofs.setdefault('outside_shelf',own)
            if min(new_low)>edge:
                proofs.setdefault('whole_not_revisited',own)
            if own['actual_reentry']:
                proofs.setdefault('equal_price_later',own)
    return proofs


def source():
    for r in [*from_development(),*from_supplementary()]:
        yield r
    manual=read(HERE/'短窗源外人工冻结.json')['refs']
    for r in read(HERE/'短窗源外裸图输入.json'):
        sha=r['prefix']['sha256']
        yield dict(id=sha,role='new-physical-comp',prior='S',
                   truth=manual[sha],chart=r['prefix']['dataset'],e=r['end'])


def main():
    results=[]
    counters=Counter()
    for r in source():
        if r['prior']!='S':
            continue
        xs=witness(r['chart']['bars'],r['e'])
        role=r['role']
        counters[role+'/n']+=1
        for arm in xs:
            flag='loss' if r['truth']=='S' else 'gain' if r['truth']=='C' else 'unscored'
            counters[role+'/'+arm+'/'+flag]+=1
        if xs:
            results.append({k:r[k] for k in ('id','truth','role')}|dict(
                symbol=r['chart']['symbol'],proofs=xs))
    with (HERE/'真换层后来同价预检.json').open('x') as f:
        json.dump(dict(counts=dict(counters),cases=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counters),[(r['symbol'],r['truth'],list(r['proofs'])) for r in results],flush=True)


if __name__=='__main__':
    main()
