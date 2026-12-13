"""Invalidate a retained edge after completed candles transact wholly beyond it."""
from collections import Counter
import json

import numpy as np

from 旧支撑对侧仍在范围内 import HERE, evidence as band, sources_with_fixed_reference


def witness(bars,end,side):
    event=band(bars,end,side)
    if not event or not event['terminal_attached']:
        return None
    p=event['facts']
    s=1 if side=='long' else -1
    floor=s*p['rail']
    key='High' if s==1 else 'Low'
    cap=s*np.asarray([v[key] for v in bars[p['first']:end+1]])
    # Two wholly detached candles have no traded quote on the old rail.
    # Wicks that test outside and come back still overlap by construction.
    outside=cap<floor
    if np.any(outside[:-1]&outside[1:]):
        return None
    return p|dict(full_candles_past_early_rail=int(outside.sum()))


def main():
    rows=[]
    counts=Counter()
    for r in sources_with_fixed_reference():
        role=r['role']
        counts[role+'/n']+=1
        if r['prior']!='C':
            continue
        p=witness(r['chart']['bars'],r['e'],r['entry'][1])
        if not p:
            continue
        flag='gain' if r['truth']=='S' else 'loss' if r['truth']=='C' else 'unscored'
        counts[f'{role}/{flag}']+=1
        rows.append(dict(id=r['id'],role=role,symbol=r['chart']['symbol'],
                         truth=r['truth'],point=r['entry'],proof=p))
    with (HERE/'完整成交越界保护预检.json').open('x') as f:
        json.dump(dict(counts=counts,rows=rows),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)
    print([(r['symbol'],r['truth']) for r in rows])


if __name__=='__main__':
    main()
