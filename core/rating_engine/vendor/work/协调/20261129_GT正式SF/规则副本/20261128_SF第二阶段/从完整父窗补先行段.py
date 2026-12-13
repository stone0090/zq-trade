"""Restore only missing prelaunch proposals; preserve the sealed 200-bar scores."""
from collections import Counter
from pathlib import Path
import json
import runpy
import subprocess
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
PHASE=HERE.parent/'20261128_SF先行释放'
RUNTIME=PHASE/'行情入口.py'
BASELINE=PHASE/'全范围与改档冷算验收.json'
OUT=HERE/'从完整父窗补先行段开发.json'


def additional(bars, side, first, launch, find_peaks, adjustment):
    """Use the same action features and volatility units for newly visible starts."""
    original_left=max(0,launch-200)
    if not 0<=first<original_left:
        return []
    anchor=max(0,first-32)
    direction=1 if side=='long' else -1
    prices={d:direction*np.asarray([v[d] for v in bars[:launch]]) for d in ('Open','Close','High','Low')}
    hi,lo=(prices[d][anchor:] for d in (('High','Low') if side=='long' else ('Low','High')))
    op,close=prices['Open'][anchor:],prices['Close'][anchor:]
    unit=max(float(np.median(hi[original_left-anchor:]-lo[original_left-anchor:])),1e-7)
    width=np.maximum(hi-lo,.02*unit)
    body=close-op
    pushes=set(np.flatnonzero((body>=unit)&(body>=.5*width)))
    starts=sorted(set(find_peaks(-lo,prominence=.45*unit,distance=2)[0]) | pushes)
    ends=sorted(set(find_peaks(hi,prominence=.45*unit,distance=2)[0]) | pushes)
    travel=np.r_[0.,np.cumsum(abs(np.diff(close)))]
    picked=[]
    for b in ends:
        if b>=len(close)-2:
            continue
        pool=[a for a in starts if first<=a+anchor<=b+anchor and b-a<96]
        shortlist=set(pool[-3:])
        trough=np.inf
        for a in reversed(pool):
            if lo[a]<trough-.15*unit:
                shortlist.add(a)
                trough=lo[a]
        for a in sorted(shortlist):
            if a+anchor>=original_left:
                continue
            advance=(hi[b]-lo[a])/unit
            net=(close[b]-op[a])/unit
            if advance<1. or net<=0. or (a==b and b not in pushes):
                continue
            if hi[a:b+1].max()>hi[b]+unit or lo[a:b+1].min()<lo[a]-unit:
                continue
            distance=(travel[b]-travel[a]+abs(close[a]-op[a]))/unit
            after=lo[b+1:]
            level=float(hi[max(0,a-32):a].max()) if a else float(hi[a])
            basic=[np.log1p(b-a),np.log1p(len(close)-b-1),np.log1p(advance),
                   net/advance,net/max(distance,.01),(hi[b]-after.min())/(unit*advance),
                   (hi[b]-level)/unit,(close[b]-level)/unit,
                   np.mean(close[b+1:]<hi[b]-.5*unit),np.max(body[a:b+1])/unit,
                   (close[-1]-hi[b])/unit,(after.argmin()+1)/(len(after)+1)]
            left,right=anchor+int(a),anchor+int(b)
            x=basic+adjustment(prices,launch,side,left,right)
            assert len(x)==28 and np.isfinite(x).all()
            picked.append((left,right,x))
    return picked


def measure(w,rule,request):
    market,p,span,shared,launch=(request[n] for n in ('market','prediction','span','shared','launch'))
    start,stop=span
    side=p['direction']
    from v5_prior_release import find_peaks
    from v5_release_adjustment import adjustment
    assert start==shared[0] and stop==launch-1 and 0<=start<max(0,launch-200)
    check=w.assembly.sf_features(market,p['bar'],side)
    assert check['sha']==p['entry_sha'] and check['launch']==launch
    head=w.model.engine.sf
    def score(candidates):
        if not candidates:
            return []
        X=(np.asarray([r[2] for r in candidates])-head['mean'])/head['scale']
        p=w.assembly.expit(X@head['beta'][:-1]+head['beta'][-1])
        return sorted([(a,b,float(q)) for (a,b,_),q in zip(candidates,p,strict=True)],key=lambda r:-r[2])
    known=score([q for q in check['runs'] if start<=q[0]<=q[1]<=stop])
    supplement=score(additional(market['bars'],side,start,launch,find_peaks,adjustment))
    choices=sorted(known+supplement,key=lambda r:-r[2])
    assert all(start<=a<=b<=stop for a,b,_ in choices)
    protected=rule(market['bars'],span,side)
    proposed=bool(choices and choices[0][2]<=.5 and protected is None)
    return dict(input=w.deps.digest(market),entry=p['entry_sha'],span=span,coverage_gap=max(0,launch-200)-start,
                retained=len(known),additional=len(supplement),old_best=known[0] if known else None,
                new_best=supplement[0] if supplement else None,complete_best=choices[0] if choices else None,
                protection=protected,proposal='1st' if proposed else None)


def worker():
    implementation=runpy.run_path(str(RUNTIME))
    w=implementation['Worker']()
    rule=runpy.run_path(str(implementation['RULE']))['contains_renewed_trade']
    with w.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            print(json.dumps(measure(w,rule,json.loads(line)),ensure_ascii=False,allow_nan=False),flush=True)


def main():
    setup=runpy.run_path(str(PHASE/'训练组基线与释放取证.py'))
    a,_=setup['current_scope']()
    scope=a['scope']
    receipt=scope.read(BASELINE)
    assert receipt['stage_reached'] and receipt['score']['research_229']['candidate']['prefix']['sf']['correct']==64
    assert receipt['stamp']['scope']==scope.sha(a['MANIFEST'])
    assert receipt['stamp']['runtime']==scope.sha(RUNTIME)
    truth,inputs={},{}
    stage=runpy.run_path(str(PHASE/'SF第一阶段验收.py'))
    for row in a['read_rows']():
        if row['role']!='development':
            continue
        key=row['id']
        p=receipt['replayed'].get(key,{}).get('prediction') or a['candidate'](row)
        old=a['guard']['record'](row['reference'],p)
        grade=setup['accepted_sf'](a,row,p,old)
        if not grade or p['grades']['sf']!='2nd':
            continue
        source=setup['LK'].parent.parent
        scope_meta=stage['archive'](row,a,source,p)
        span,shared,launch=(scope_meta[k] for k in ('observed','shared','launch'))
        if not span or not shared or span[0]!=shared[0] or span[-1]!=launch-1 or span[0]>=max(0,launch-200):
            continue
        truth[key]=dict(reference=grade,source=row['cluster'],symbol=row['dataset']['symbol'],
                        input=scope.scope.digest(row['dataset']),entry=p['entry_sha'])
        inputs[key]=dict(market=row['dataset'],prediction=p,span=span,shared=shared,launch=launch)
    run=subprocess.run([sys.executable,'-I','-B',str(Path(__file__)),'market'],
                       input=''.join(json.dumps(x,allow_nan=False)+'\n' for x in inputs.values()),
                       text=True,capture_output=True,timeout=150)
    if run.returncode:
        raise RuntimeError(run.stderr[-3500:])
    data={}
    score=Counter()
    for (key,r),value in zip(truth.items(),map(json.loads,run.stdout.splitlines()),strict=True):
        assert value['input']==r['input'] and value['entry']==r['entry']
        score['observed']+=1
        score['added_proposals']+=value['additional']
        score['changed_best']+=value['complete_best']!=value['old_best']
        if value['proposal']:
            score['gained' if r['reference']=='1st' else 'lost']+=1
        data[key]=dict(**r,market=value)
    scope.save_once(OUT,dict(stamp=dict(baseline=scope.sha(BASELINE),scope=scope.sha(a['MANIFEST']),
                   runtime=scope.sha(RUNTIME),code=scope.sha(Path(__file__))),results=data,counts=score))
    print(dict(score),flush=True)
    for r in data.values():
        v=r['market']
        print(r['symbol'],r['reference'],v['coverage_gap'],v['additional'],v['old_best'],v['new_best'],
              bool(v['protection']),v['proposal'],flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['market']:
        sys.argv[1:]=[]
        worker()
    else:
        main()
