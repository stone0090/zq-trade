"""Test whether bar 90 was inside an unfinished move, with a later independent reversal."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
LAST=HERE.parent/'20261201_DL来路确认'
INNER=HERE.parent/'20261201_DL内层缺口'
sys.path[:0]=[str(LAST),str(INNER)]
from 同向推进的第九十根 import supported_cohorts,source_rows,read
from 单根收盘换层 import new_cases
from 往返证据 import confirmed_turns
from 收盘换层门禁 import witness as accepted_short


def trace_moves(bars,end):
    q=end-89
    if q<36:
        return {}
    start=q-36
    candles=np.asarray([[r[k] for k in ('Open','High','Low','Close')] for r in bars[start:end+1]])
    o,h,l,close=candles.T
    u=float(np.median((h-l)[-90:]))
    if u<=0:
        return {}
    # Smooth overlapping 3-close observations, but prove the pivotal
    # move from actual closes and bodies.
    paid=(o+close)/2
    center=np.r_[paid[0], np.median(np.lib.stride_tricks.sliding_window_view(paid,3),axis=1),paid[-1]]
    later=center[-24:]
    local_range=float(np.diff(np.quantile(later,[.1,.9]))[0])
    votes={}
    for sign in (-1,1):
        signed=center*sign
        for scale in (max(3*u,local_range/2),max(5*u,local_range)):
            turns=confirmed_turns(signed,scale)
            legs=[(a,b) for a,b in zip(turns,turns[1:]) if a[2]==1 and b[2]==-1
                  and a[0]<36<b[0]<len(center)-24]
            for a,b in legs:
                if min(a[1]-signed[36],signed[36]-b[1])<3*u:
                    continue
                afterwards=signed[b[0]+1:]
                old_side=signed[36]
                if float(np.median(afterwards[-24:]))<old_side+2*u:
                    continue
                first_back=np.flatnonzero(afterwards>=old_side+u)
                if not len(first_back):
                    continue
                joined=b[0]+1+int(first_back[0])
                remaining=signed[joined:]
                if np.count_nonzero(remaining<=b[1]+scale/2)>=2:
                    continue
                if np.count_nonzero(signed[a[0]:b[0]+1]>=old_side+u)<3:
                    continue
                facts=dict(q=q,old_pivot=a[0]+start,turn=b[0]+start,reclaim=joined+start,
                           direction=sign,unit=u,trough=float(sign*b[1]),old_price=float(sign*old_side),
                           old_range=float(a[1]-b[1]),late_width=local_range)
                votes.setdefault('pivot',facts)
                if float(np.quantile(remaining,.1))>=old_side:
                    votes.setdefault('held_reversal',facts)
                if scale>=max(5*u,local_range):
                    votes.setdefault('wide_pivot',facts)
    return votes


def main():
    q={x['id']:x for x in [*supported_cohorts(),*source_rows(),*new_cases()]}
    results=[]
    flags=Counter()
    for row in q.values():
        scope=row['role']
        if row['prior']!='S':
            continue
        bars=row['dataset']['bars'];end=row['end']
        if accepted_short(bars,end).get('body_or_gap'):
            continue
        flags[scope+'/S']+=1
        shape=trace_moves(bars,end)
        if shape:
            results.append({k:row[k] for k in ('id','symbol','role','truth')}|dict(proof=shape))
        for name in shape:
            flags[scope+'/'+name+('/gain' if row['truth']=='C' else '/loss')]+=1
    with (HERE/'转折前来路对照.json').open('x') as out:
        json.dump(dict(counts=dict(flags),results=results),out,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(flags),[(r['symbol'],r['truth'],list(r['proof'])) for r in results],flush=True)


if __name__=='__main__':
    main()
