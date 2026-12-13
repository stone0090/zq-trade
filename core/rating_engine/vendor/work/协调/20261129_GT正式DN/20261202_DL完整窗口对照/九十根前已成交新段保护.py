"""Protect a real new area that was already established before the 90th bar."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from 新来源实际森林入参 import market_sources
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
WINDOW=32


def established(chart,point):
    at,d=point[:2]
    bars=chart['bars'][:at+1]
    end=at-int(measure_entry(bars,d)['proposal_bars'])
    q=end-89
    if q<WINDOW+19:
        return None
    left=q-WINDOW-19
    o,h,l,c=np.asarray([[b[k] for k in ('Open','High','Low','Close')]
                        for b in bars[left:end+1]],dtype=float).T
    idx=q-left
    u=float(np.median((h-l)[idx:]))
    if u<=0:
        return None
    for order in (1,-1):
        signed=order*c
        mid=order*(o+c)/2
        low=np.minimum(order*o,signed)
        for j in range(idx-16,idx-2):
            old=float(np.max(mid[j-19:j]))
            if not (signed[j-1]<=old<signed[j] and order*(c[j]-o[j])>=u):
                continue
            if not np.all((mid[j+1:j+3]>old)&(signed[j+1:j+3]>old)):
                continue
            if np.min(low[idx:])<=old:
                continue
            return dict(query=q,confirmed=left+j+2,old_edge=order*old,
                        new_edge=order*float(np.min(low[idx:])),direction=order,settled=True)
    return None


def main():
    candidates=json.loads((HERE/'往返特征分来源校准.json').read_bytes())['changes']
    source={r['id']:r for r in market_sources()}
    checked=[]
    for r in candidates:
        m=source[r['id']]
        proof=established(m['chart'],m['point'])
        checked.append(dict(symbol=r['symbol'],label=r['truth'],
                            score=r['estimated'],safety=proof))
        print(r['symbol'],r['truth'],bool(proof),flush=True)
    with (HERE/'九十根前已成交保护预检.json').open('x') as f:
        json.dump(dict(rows=checked,code=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    main()
