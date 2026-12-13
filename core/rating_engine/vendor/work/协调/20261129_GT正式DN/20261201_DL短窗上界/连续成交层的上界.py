"""Estimate short-window bounds from actual acceptance on both sides of a relocation."""
from collections import Counter
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'20261201_DL整理归属'))
from 价格复现的起点排序 import from_development,from_supplementary


def limits(a):
    return np.quantile(a,[.2,.5,.8])


def consecutive(vec):
    ids=np.flatnonzero(vec[:-1] & vec[1:])
    return int(ids[-1]+1) if len(ids) else None


def detect(bars,end):
    """Require older acceptance at the 90th bar and continued occupation at the new level."""
    q=end-89
    if q<24:
        return {}
    prep=q-19
    o,h,l,c=np.asarray([[b[k] for k in ('Open','High','Low','Close')] for b in bars[prep:end+1]]).T
    unit=float(np.median((h-l)[-90:]))
    if unit<=0:
        return {}
    bodies=(o+c)*.5
    q-=prep
    out={}
    for side in (1,-1):
        close=side*c
        paid=side*bodies
        anchor=limits(paid[q-12:q+7])
        # Around the 90th timestamp there is a real traded band: before
        # and after this timestamp overlap. An unfinished decline is tested separately.
        early=limits(paid[q-12:q])
        through=limits(paid[q:q+7])
        if min(early[2],through[2])<max(early[0],through[0])-.5*unit:
            continue
        middle_q=paid[q]
        old_high=anchor[2]
        if not anchor[0]-unit<=middle_q<=old_high+unit:
            continue
        for t in range(q+8,len(paid)-17):
            before=paid[t-8:t]
            soon=paid[t:t+8]
            after=paid[t:]
            # Need a price change, not the arbitrary partition of one tilt.
            if np.quantile(before,.25)>old_high+unit or np.median(soon)<=old_high+unit:
                continue
            pieces=np.array_split(after,min(4,len(after)//8))
            low=np.array([limits(x)[0] for x in pieces])
            centers=np.array([np.median(x) for x in pieces])
            final=limits(after[-14:])
            if min(centers)<=old_high+unit or final[0]<=old_high:
                continue
            median_lag=consecutive((paid[t:]<=anchor[1]) & (close[t:]<=anchor[1]))
            if median_lag is not None:
                continue
            if close[-1]<=old_high:
                continue
            # Treat the cut as an upper bound. The exact first K of the
            # latest balance can be further right than the separation.
            proof=dict(start=t+prep,end=end,q=q+prep,side=side,age=end-t-prep+1,
                       old=anchor.tolist(),minimum_new_center=float(min(centers)),
                       minimum_new_quantile=float(min(low)),post_floor=float(final[0]),unit=unit)
            if min(low)>old_high:
                out.setdefault('persistent',proof)
            if min(low)>old_high+unit:
                out.setdefault('separated',proof)
    return out


def main():
    tests=[*from_development(),*from_supplementary()]
    counts=Counter()
    changes=[]
    for r in tests:
        role=r['role']
        counts[role+'/n']+=1
        if r['prior']!='S':
            continue
        counts[role+'/prior_S']+=1
        facts=detect(r['chart']['bars'],r['e'])
        if not facts:
            continue
        for arm,d in facts.items():
            assert d['q']<d['start']<=d['end'] and d['age']<90
            key='gain' if r['truth']=='C' else 'loss' if r['truth']=='S' else 'unscored'
            counts[f'{role}/{arm}/{key}']+=1
        changes.append({k:r[k] for k in ('id','role','truth','entry','prior')}|
                       dict(symbol=r['chart']['symbol'],facts=facts))
    with (HERE/'持续成交层预检.json').open('x') as f:
        json.dump(dict(counts=dict(counts),changes=changes),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)
    print([(x['symbol'],x['role'],x['truth'],list(x['facts'])) for x in changes],flush=True)


if __name__=='__main__':
    main()
