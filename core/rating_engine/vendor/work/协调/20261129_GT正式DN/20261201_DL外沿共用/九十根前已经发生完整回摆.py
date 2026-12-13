"""Require the matching earlier regime to be active by the 90th observed candle."""
from collections import Counter
from hashlib import sha256
import json

import numpy as np

from 完整成交越界解除旧支撑 import HERE,witness as wide,sources_with_fixed_reference
from 两次被拒的启动外沿 import read


def witness(bars,end,side):
    p=wide(bars,end,side)
    if p is None:
        return None
    s=1 if side=='long' else -1
    q=end-89
    floor=s*p['rail']
    unit=p['unit']
    if q<29:
        return None
    c=s*np.asarray([b['Close'] for b in bars[q-28:q+1]])
    paid=s*np.asarray([(b['Open']+b['Close'])/2 for b in bars[q-28:q+1]])
    # By K90 the preceding push must have crossed the candidate floor,
    # reached a real previous reaction, and already come back. The K90
    # candle of an unresolved push cannot borrow from the future.
    for ret in range(len(c)-9,len(c)-1):
        if c[ret]<=floor+3*unit or c[-1]>=c[ret]-1.5*unit:
            continue
        anchor=np.flatnonzero((c[:ret]<=floor-unit/2)&(paid[:ret]<=floor-unit/2))
        if not len(anchor):
            continue
        crossed=int(anchor[-1])
        if ret-crossed<3 or len(c)-1-ret<2:
            continue
        if min(c[crossed+1:ret])<floor-unit/2:
            continue
        if max(c[ret+1:])>=c[ret]:
            continue
        return p|dict(prior_floor=crossed+q-28,already_reversed=ret+q-28,
                      close_k90=float(s*c[-1]))
    return None


def independent_as_fixed():
    path=HERE/'新支撑补证裸图输入.json'
    notes=read(HERE/'新支撑补证人工冻结.json')
    assert notes['inputs']==sha256(path.read_bytes()).hexdigest()
    for r in read(path):
        sha=r['prefix']['sha256']
        yield dict(id=sha,role='new-structure-control',chart=r['prefix']['dataset'],e=r['end'],
                   entry=(r['at'],r['side'],sha),prior='C',truth=notes['refs'][sha])


def main():
    counts=Counter()
    results=[]
    for r in [*sources_with_fixed_reference(),*independent_as_fixed()]:
        role=r['role']
        counts[role+'/n']+=1
        if r['prior']!='C':
            continue
        b=r['chart']['bars']
        end=r['e']
        s=r['entry'][1]
        in_scope=wide(b,end,s)
        if not in_scope:
            continue
        p=witness(b,end,s)
        t=r['truth']
        action='uncertain' if t is None else 'gain' if t=='S' else 'loss'
        counts[role+'/previous/'+action]+=1
        if p:
            counts[role+'/verified/'+action]+=1
        results.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=role,truth=t,
                            activated=p is not None,details=p))
    with (HERE/'九十根前状态已转预检.json').open('x') as f:
        json.dump(dict(counts=counts,results=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts))
    print([(r['symbol'],r['truth'],r['activated']) for r in results],flush=True)


if __name__=='__main__':
    main()
