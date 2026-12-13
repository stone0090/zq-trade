"""Measure event order at the 90th candle using only prices visible at the chosen entry."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
EARLIER=HERE.parent/'20261201_DL短窗上界'
sys.path.insert(0,str(EARLIER))
from 连续成交层的上界 import from_development,from_supplementary
from 价格复现的起点排序 import read
from 研究行情入口 import runtime


def market_cases():
    yield from from_development()
    yield from from_supplementary()
    notes=read(EARLIER/'短窗源外冷算验收.json')['cases']
    charts={r['symbol']:r for r in read(EARLIER/'短窗源外裸图输入.json')}
    for a in notes:
        if not a['aligned_before']:
            continue
        m=charts[a['symbol']]
        yield dict(id=m['prefix']['sha256'],role='new-reference',chart=m['full'],
                   truth=a['manual'],prior=a['change']['before']['prediction']['grades']['dl'],
                   e=m['end'],entry=tuple(a['reference']))


def runs(x):
    a=np.flatnonzero(np.diff(np.r_[False,x,False]))
    return list(zip(a[::2],a[1::2],strict=True))


def events(bars,q,end):
    from terminal_launch import launch_at
    from swing_break_retest import break_at
    origins=[]
    for t in range(max(55,q-10),end-3):
        prefix=bars[:t+3]
        current=bars[t]
        if current['Close']==current['Open']:
            continue
        side='long' if current['Close']>current['Open'] else 'short'
        s=1 if side=='long' else -1
        narrow=launch_at(prefix,t,side)
        ordinary=break_at(prefix,t,side)
        options=[v for v in (narrow.level if narrow else None,
                             ordinary.boundary if ordinary else None) if v is not None]
        if not options:
            continue
        level=max(options,key=lambda k:s*k)
        origin=dict(t=t,side=s,rail=level,both=bool(narrow and ordinary),swing=bool(ordinary))
        origins.append(origin)
    return origins


def observe(row):
    w=runtime()
    from scripts.v3_benchmark.modular_v5.facts import plain
    bars=row['chart']['bars'][:row['e']+1]
    end=row['e']
    q=end-89
    if q<25:
        return None
    o,h,l,c=np.asarray([[a[k] for k in ('Open','High','Low','Close')] for a in bars]).T
    unit=float(np.median((h-l)[q:]))
    if unit<=0:
        return None
    p=(o+c)*.5
    with w.deps.threadpool_limits(limits=1):
        releases=events(bars,q,end)
    # These accepted rotations are anchored to the price territory around
    # K90. A later equal price does not count unless it is actually occupied.
    a,b=np.quantile(p[q-7:q+9],[.12,.88])
    width=max(b-a,unit)
    lo=float(a-unit*.35)
    hi=float(b+unit*.35)
    settled=(p>=lo)&(p<=hi)&(c>=lo)&(c<=hi)
    phases={}
    for event in releases:
        t,s,hit=event['t'],event['side'],event['rail']
        lower,upper=sorted((s*lo,s*hi))
        signed=s*p
        closes=s*c
        dep=upper+unit
        if not (q-7<=t<=q+60 and s*hit>lower and s*hit<=dep):
            continue
        if not any(i<=q<j+2 and j-i>=2 for i,j in runs(settled[:t+1])):
            continue
        # After a genuine first release, demand multiple closed trades
        # completely outside the first range, followed by a true reversal.
        outside=(signed[t:]>=dep)&(closes[t:]>=dep)
        motion=[(a+t,b+t) for a,b in runs(outside) if b-a>=10]
        if not motion:
            continue
        left,right=max(motion,key=lambda pair:pair[1]-pair[0])
        if left-t>6:
            continue
        strength=float(np.max(signed[left:right])-upper)
        if strength<width+unit:
            continue
        for later in releases:
            r=later['t']
            if later['side']==s or not (max(q+1,left+6)<=r<=end-5):
                continue
            if float(np.min(closes[r:r+8]))<upper+unit/2:
                back=[(u+r,v+r) for u,v in runs(settled[r:]) if v-u>=2]
                if not back:
                    continue
                comeback=back[0]
                if end-comeback[0]+1>24:
                    continue
                reentry=dict(q=q,end=end,old_band=[lo,hi],release=event,reverse=later,
                             absence=[left,right],reentry=list(comeback),
                             width=width,advance=strength,unit=unit)
                phases.setdefault('two_real_events',reentry)
                # The return itself has not established the far side of the
                # old occupied rail. That is a separate measurable condition.
                if max(closes[comeback[0]:])<=upper+unit/2 and min(closes[comeback[0]:])>=lower-unit/2:
                    phases.setdefault('partial_return',reentry)
    # A stale-price touch is different from repeated rotations on both sides
    # that began at K90 and remained related to its original paid territory.
    cluster=[(a+q,b+q) for a,b in runs(settled[q:]) if b-a>=2]
    recurrence=None
    if len(cluster)>=3 and cluster[-1][0]-cluster[0][1]>=40 and cluster[0][0]-q<=5:
        intervals=[]
        for a,b in zip(cluster,cluster[1:]):
            y=p[a[1]:b[0]]
            if len(y):
                below=float(lo-np.min(y))
                above=float(np.max(y)-hi)
                if max(below,above)>=unit and min(below,above)<unit:
                    intervals.append((int(a[1]),int(b[0]),1 if above>below else -1))
        if len({z[2] for z in intervals})==2 and cluster[-1][0]>=end-25:
            recurrence=dict(q=q,end=end,paid_band=[lo,hi],use=cluster,rotations=intervals,unit=unit)
    return plain({k:row[k] for k in ('id','role','truth','prior','entry')}|dict(
        symbol=row['chart']['symbol'],q=q,events=releases,phases=phases,recurrence=recurrence))


def main():
    roster=list(market_cases())
    with ProcessPoolExecutor(6) as p:
        results=[r for r in p.map(observe,roster,chunksize=3) if r]
    result=Counter()
    for r in results:
        old,truth,role=(r[k] for k in ('prior','truth','role'))
        result[role+'/n']+=1
        if old=='S' and r['phases']:
            for a in r['phases']:
                lab='gain' if truth=='C' else 'loss' if truth=='S' else 'unscored'
                result[role+'/'+a+'/'+lab]+=1
        if old=='C' and r['recurrence']:
            lab='gain' if truth=='S' else 'loss' if truth=='C' else 'unscored'
            result[role+'/rotations/'+lab]+=1
    with (HERE/'事件归属预检.json').open('x') as f:
        json.dump(dict(counts=dict(result),rows=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(result),flush=True)
    print([(r['symbol'],r['role'],r['truth'],r['prior'],list(r['phases']),bool(r['recurrence']))
           for r in results if r['phases'] or r['recurrence']],flush=True)


if __name__=='__main__':
    main()
