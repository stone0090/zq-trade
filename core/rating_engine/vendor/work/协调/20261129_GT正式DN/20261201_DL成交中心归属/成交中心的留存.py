"""Distinguish leaving an occupied price level from revisiting a wider adjustment."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
for part in ('20261201_DL短窗上界','20261201_DL有效收线','20261201_DL时序归属'):
    sys.path.insert(0,str(HERE.parent/part))
from 连续两次远端破位 import sources as old_sources, read
from 收线的结构归属 import HERE as CLOCK, runtime


def latest_refs():
    data={c['prefix']['sha256']:c for c in read(CLOCK/'末根轻越界裸图输入.json')}
    for r in read(CLOCK/'短端固定入口档位对照.json'):
        if not r['same_entry']:
            continue
        chart=data[r['id']]['prefix']['dataset']
        yield dict(role='current-reference',chart=chart,truth=r['truth'],entry=r['reference'],
                   prior=r['prior'],id=r['id'])


def resolve(r):
    runtime()
    from v3_entry_events import measure_entry
    at,direction,_=r['entry']
    count=measure_entry(r['chart']['bars'][:at+1],direction)['proposal_bars']
    return r|dict(e=at-int(count))


def sources():
    yield from old_sources()
    with ProcessPoolExecutor(3) as pool:
        yield from pool.map(resolve,latest_refs())


def joined(x):
    return bool(np.any(x[:-1]&x[1:]))


def measure(bars,end,direction):
    q=end-89
    if q<28 or direction not in ('long','short'):
        return {}
    h,l,o,c=np.asarray([[b[k] for k in ('High','Low','Open','Close')]
                        for b in bars[q-22:end+1]],dtype=float).T
    offset=q-22
    q-=offset
    s=1 if direction=='long' else -1
    p=s*(o+c)/2
    z=s*c
    most=(h if s==1 else -l)
    least=(l if s==1 else -h)
    unit=float(np.median((h-l)[q:]))
    if not unit>0:
        return {}
    anchor=float(np.median(p[q-5:q+6]))
    final=p[-12:]
    results={}
    for pivot in range(q+8,len(p)-10):
        back=p[pivot-20:pivot]
        before=z[pivot-20:pivot]
        old=np.quantile(back,[.15,.50,.85])
        if old[2]-old[0]>4*unit:
            continue
        if abs(np.median(back[:8])-np.median(back[-8:]))>unit:
            continue
        near=old[0]
        core=old[1]
        # The existing old center may permit lower-edge taps. A sustained
        # return to actual common trade would retain it.
        after=p[pivot:]
        closed=z[pivot:]
        first=p[pivot:pivot+6]
        if np.median(first)<near+unit/2 or np.median(final)<near+unit:
            continue
        if np.median(before[-5:])>near+unit/2:
            continue
        offer=min(anchor,core)
        if offer<near-unit:
            continue
        center_reached=(after<=offer)&(closed<=offer)
        if joined(center_reached):
            continue
        if np.median(first)<=offer or np.median(final)<=offer:
            continue
        if min(np.median(part) for part in np.array_split(after,3))<=offer+unit/2:
            continue
        proof=dict(q=q+offset,cut=pivot+offset,end=end,side=direction,unit=unit,
                   q_center=float(s*anchor),old_center=float(s*core),old_edge=float(s*near),
                   depth=float(np.median(final)-offer),length=end-pivot-offset+1)
        results.setdefault('occupied_centers_left',proof)
        if (np.min(after)>near and min(closed)>near):
            results.setdefault('entire_paid_area_left',proof)
        # A firm reset is measured independently of the ranker. Observe
        # overlap at the old physical boundary followed by closed trade on
        # the new side, then a new rotation near the far end.
        pre=most[pivot-12:pivot]
        post=least[pivot:pivot+5]
        body_cut=float(p[pivot]-p[pivot-1])
        impulse=bool(body_cut>=unit or np.min(post[:2])>pre[-1])
        if impulse and joined((after>offer+unit)&(closed>offer+unit)):
            results.setdefault('impact_then_new_center',proof|dict(
                boundary_cut=body_cut,gap=float(post[0]-pre[-1])))
    return results


def main():
    c=Counter()
    matches=[]
    for r in sources():
        role=r['role']
        c[role+'/n']+=1
        if r['prior']!='S':
            continue
        outcomes=measure(r['chart']['bars'],r['e'],r['entry'][1])
        if not outcomes:
            continue
        status='unscored' if r['truth'] is None else 'gain' if r['truth']=='C' else 'loss'
        for arm in outcomes:
            c[f'{role}/{arm}/{status}']+=1
        matches.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=role,entry=r['entry'],
                            refs=r['truth'],outcomes=outcomes))
    d=json.dumps(dict(counts=c,matches=matches),ensure_ascii=False,allow_nan=False,indent=2)
    with (HERE/'旧成交中心离开预检.json').open('x') as f:
        f.write(d+'\n')
    print(dict(c))
    print([(r['symbol'],r['role'],r['refs'],list(r['outcomes'])) for r in matches])


if __name__=='__main__':
    main()
