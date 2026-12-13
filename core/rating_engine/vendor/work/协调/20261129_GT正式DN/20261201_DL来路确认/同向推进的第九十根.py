"""Decide whether the age cutoff lies within a one-way approach to a later price range."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'20261201_DL宽窗锚点'
sys.path.insert(0,str(PREV))
from 左端先止跌 import supported_cohorts,read
from 宽窗初段实质回访 import source_rows


def price_series(bars,end):
    q=end-89
    if q<24:
        return None
    block=bars[q-24:end+1]
    o,h,l,c=np.array([[r[k] for k in ('Open','High','Low','Close')] for r in block]).T
    p=(o+c)/2
    u=float(np.median((h-l)[-90:]))
    return (p,c,u,q) if u>0 else None


def witness(bars,end):
    source=price_series(bars,end)
    if source is None:
        return {},{}
    paid,close,u,q=source
    flags=Counter()
    results={}
    # Three equal spans around the 90th closed candle. The middle span
    # straddles it, so a gap elsewhere does not by itself make it a run.
    for s in (1,-1):
        p=s*paid
        c=s*close
        old,here,next_block=p[6:18],p[18:30],p[30:42]
        left,middle,right=map(float,map(np.median,(old,here,next_block)))
        if min(middle-left,right-middle)<u:
            continue
        flags['walks_around_cutoff']+=1
        band=float(np.quantile(here,.75))
        below=p[42:]<=band
        paired=below[:-1]&below[1:]
        if np.any(paired):
            continue
        flags['did_not_reoccupy_start']+=1
        # At least one genuine close remained advanced over the
        # whole initial trading band during each later 30-bar block.
        if min(np.median(p[54:84]),np.median(p[84:]))<=max(here)+u:
            continue
        flags['new_area_held']+=1
        features=dict(q=q,side=s,unit=u,medians=[s*x for x in (left,middle,right)],
                      last_revisit=q+int(np.flatnonzero(p<=band)[-1])-24,
                      q_band=s*band, distance=float((min(p[42:])-band)/u))
        results['approach']=features
        # Verify the same approach directly in settlements, removing
        # cases where opening spikes alone account for the path.
        a,b,d=map(np.median,(c[6:18],c[18:30],c[30:42]))
        if min(b-a,d-b)<u or np.any((c[42:-1]<=b)&(c[43:]<=b)):
            continue
        flags['close_confirms']+=1
        results['confirmed_close']=features|dict(close_medians=[float(s*x) for x in (a,b,d)])
        # Inspect whether this is the same-direction completion of a real
        # move out of the earlier paid zone, with no full recovery.
        if min(p[42:])<=float(np.max(old))+u:
            continue
        visit=(p[:18]>=right-u)
        if np.any(visit[:-1]&visit[1:]):
            continue
        flags['never_in_new_zone_before']+=1
        results['no_prior_stay']=results['confirmed_close']
    return dict(flags),results


def main():
    rows=list({r['id']:r for r in [*supported_cohorts(),*source_rows()]}.values())
    counts=Counter()
    found=[]
    for row in rows:
        scope=row['role']
        if row['prior']!='S':
            continue
        counts[scope+'/S']+=1
        flags,proof=witness(row['dataset']['bars'],row['end'])
        for k in flags:
            counts[scope+'/'+k]+=1
        if not proof:
            continue
        found.append({k:row[k] for k in ('id','role','symbol','truth','prior')}|dict(proof=proof))
        for arm in proof:
            counts[scope+'/'+arm+('/gain' if row['truth']=='C' else '/loss')]+=1
    with (HERE/'同向推进预检.json').open('x') as f:
        json.dump(dict(counts=dict(counts),changes=found),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)
    print([(r['symbol'],r['role'],r['truth'],list(r['proof'])) for r in found],flush=True)


if __name__=='__main__':
    main()
