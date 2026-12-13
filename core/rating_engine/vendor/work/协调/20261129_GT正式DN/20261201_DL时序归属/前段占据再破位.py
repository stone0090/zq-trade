"""Reject double breaks inside the running consolidation's existing adverse side."""
from collections import Counter
import json

import numpy as np

from 连续两次远端破位 import HERE, sources, witness


def evidence(bars,end,direction):
    p=witness(bars,end,direction,failed_bounce=True).get('outer_wick')
    if p is None:
        return None
    first=p['first_departure']
    q=p['q']
    sign=1 if direction=='long' else -1
    v=np.asarray([[b['Open'],b['Close']] for b in bars[q:first]])
    price=sign*np.stack((v.mean(axis=1),v[:,1]),axis=1)
    # The old range must have spent the whole comparable interval on the
    # side it later left. Require occupation in each successive phase.
    earlier=[np.median(part,axis=0).tolist() for part in np.array_split(price,3)]
    if not all(min(pair)>p['old_core'] for pair in earlier):
        return None
    return p|dict(earlier_occupation=earlier)


def main():
    counts=Counter()
    changes=[]
    for r in sources():
        role=r['role']
        counts[role+'/n']+=1
        if r['prior']!='S':
            continue
        p=evidence(r['chart']['bars'],r['e'],r['entry'][1])
        if p:
            flag='unscored' if r['truth'] is None else 'gain' if r['truth']=='C' else 'loss'
            counts[f'{role}/{flag}']+=1
            changes.append({k:r[k] for k in ('id','role','truth','prior','entry')}|dict(
                symbol=r['chart']['symbol'],evidence=p))
    with (HERE/'前段实际占据再破位预检.json').open('x') as f:
        json.dump(dict(counts=counts,changes=changes),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts))
    print([(r['symbol'],r['role'],r['truth']) for r in changes])


if __name__=='__main__':
    main()
