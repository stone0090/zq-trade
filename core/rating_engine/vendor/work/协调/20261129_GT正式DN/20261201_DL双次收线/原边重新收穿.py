"""Measure a second break after two completed returns across the incumbent's own rail."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'20261201_DL有效收线'))
from 未获成交的试探回收 import sources
from 收线的结构归属 import read
from 冻结评测 import V5
from scripts.v3_benchmark.v3_event_locator import proposals

LEVELS=V5/'模块化研究/新来源盲测_DL98/173修复_有效启动'
sys.path.extend((str(LEVELS/'正式版50例DL46_确认短台优先'),str(LEVELS)))
from outer_close_clock import crosses
from swing_break_retest import break_at
from terminal_launch import launch_at


def clock_levels(bars,at,side):
    prefix=bars[:at+3]
    actual=break_at(prefix,at,side)
    launch=launch_at(prefix,at,side)
    levels={}
    if actual:
        levels[actual.boundary]='confirmed_swing'
    if launch:
        levels.setdefault(launch.level,'launch')
    for witness in crosses(prefix,at,side,{at}):
        levels.setdefault(witness['quote'],'repeated_rail')
    return levels


def evidence(bars,point,candidates=None):
    a,side=point
    if side not in ('long','short') or a is None or not 96<=a<=len(bars)-4:
        return {}
    sign=1 if side=='long' else -1
    o,h,l,c=np.array([[sign*v[k] for v in bars] for k in
                       ('Open','High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    width=np.median((h-l)[a-32:a])
    if width<=0:
        return {}
    bodies=(o+c)/2
    levels=clock_levels(bars,a,side)
    groups=defaultdict(dict)
    limit=min(a+45,len(bars)-1)
    for quote,source in levels.items():
        level=sign*quote
        if c[a]<=level:
            continue
        returned=(c[a+1:limit]<level)&(bodies[a+1:limit]<level)
        both=np.flatnonzero(returned[:-1]&returned[1:])
        if not len(both):
            continue
        # A new crossing occurs only after traded bodies and closes have
        # completed the return, and only on the first renewed close.
        back=a+1+int(both[0])
        crossings=np.flatnonzero(c[back+2:limit+1]>level)
        if not len(crossings):
            continue
        b=back+2+int(crossings[0])
        e=(b,side)
        if candidates is not None and e not in candidates:
            continue
        if c[b]<=o[b] or c[-1]<=level:
            continue
        if any(max(x,y)<level for x,y in zip(c[b+1:],c[b+2:])):
            continue
        proof=dict(at=b,side=side,old=a,price=quote,source=source,returned=(back,back+1),
                   margin=float((c[b]-level)/width),later_open=float((o[b]-level)/width),
                   reached_old_wick=bool(h[b]>=h[a]),clears_old_wick=bool(c[b]>h[a]))
        groups['any_confirmed'][e]=proof
        if source=='confirmed_swing':
            groups['swing_only'][e]=proof
        if o[b]>level:
            groups['open_already_outside'][e]=proof
        if o[b]>level and source=='confirmed_swing':
            groups['swing_open_outside'][e]=proof
    return {arm:next(iter(result.values())) for arm,result in groups.items() if len(result)==1}


def run():
    counts=Counter()
    docs=[]
    for r in sources():
        counts[r['role']+'/n']+=1
        chart=r['chart']
        p=r['previous']
        point=(p['bar'],p['direction'])
        raw=evidence(chart['bars'],point)
        if not raw:
            continue
        coords,_=proposals(chart)
        events=evidence(chart['bars'],point,{tuple(v[:2]) for v in coords})
        refs={tuple(x[:2]) for x in r['refs']}
        note={}
        for mode,event in events.items():
            target=(event['at'],event['side'])
            before=point in refs
            after=target in refs
            name='ambiguous' if len(refs)!=1 else ('gain' if after and not before else (
                 'loss' if before and not after else 'miss'))
            counts[f'{r["role"]}/{mode}/{name}']+=1
            note[mode]=name
        if events:
            docs.append(dict(id=r['id'],symbol=chart['symbol'],role=r['role'],ref=r['refs'],
                             before=point,events=events,counts=note))
    report={'counts':dict(counts),'docs':docs,
            'script_sha':sha256(Path(__file__).read_bytes()).hexdigest()}
    with (HERE/'原边重新收穿预检.json').open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(report['counts'],flush=True)
    print([(r['symbol'],r['role'],r['counts']) for r in docs],flush=True)


if __name__=='__main__':
    run()
