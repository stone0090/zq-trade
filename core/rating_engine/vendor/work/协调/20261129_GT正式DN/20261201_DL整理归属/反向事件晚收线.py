"""Find a later opposite event from already emitted, independent price evidence."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import median
import json

from 价格复现的起点排序 import HERE,read
from 同入口窗对照 import accepted,expected,points
from 研究行情入口 import runtime


def witness(bars,old_at,old_side,pool):
    from outer_close_clock import crosses
    from terminal_launch import launch_at
    from swing_break_retest import break_at
    end=len(bars)-1
    new_side='long' if old_side=='short' else 'short'
    sign=1 if new_side=='long' else -1
    eligible={t for t,s in pool if s==new_side and max(old_at+1,end-9)<=t<=end}
    if not eligible:
        return {}
    # Require a formed second event. Use evidence from distinct observations
    # and continue to own every selected edge through the frozen last close.
    outer=crosses(bars,end,new_side,eligible)
    by_at={}
    for e in outer:
        if not e['sustained'] or sign*(bars[-1]['Close']-e['quote'])<=0:
            continue
        by_at.setdefault(e['at'],[]).append(e)
    choices=[]
    strict=[]
    for t in sorted(eligible):
        inner=launch_at(bars,t,new_side)
        swing=break_at(bars,t,new_side)
        outs=by_at.get(t,[])
        if t==end and not (inner and outs):
            continue
        if t<end and not (swing and (inner or outs)):
            if not swing:
                continue
            # A fully held close across the old swing is still usable as
            # an explicit separate control when the orthogonal signal fails.
        quotes=[x['quote'] for x in outs]
        if inner:quotes.append(inner.level)
        if swing:quotes.append(swing.boundary)
        if not quotes:
            continue
        edge=max(quotes,key=lambda p:sign*p)
        if any(sign*(b['Close']-edge)<=0 for b in bars[t:]):
            # A genuine retest can close marginally inside one of several
            # rails. Require the final close to keep the selected outer rail.
            if sign*(bars[-1]['Close']-edge)<=0:
                continue
        record=dict(at=t,side=new_side,edge=edge,range=median(
                    r['High']-r['Low'] for r in bars[t-32:t]),
                    outer=bool(outs),inner=bool(inner),swing=bool(swing))
        choices.append(record)
        if (t==end and inner and outs) or (t<end and swing and (inner or outs)):
            strict.append(record)
    best=lambda pool:max(pool,key=lambda r:(sign*r['edge'],-r['at']),default=None)
    return {'either':best(choices),'two':best(strict)}


def examine(job):
    w=runtime()
    chart=job['dataset']
    p=job['prediction']
    if p['grades']['dl']!='C':
        return None
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        candidates=[tuple(x[:2]) for x in menu['coords']]
        out=witness(chart['bars'],p['bar'],p['direction'],candidates)
        changes={}
        for mode,q in out.items():
            if q is None:
                continue
            point=(q['at'],q['side'])
            result=w.deps.at(w.ty.bank,chart,menu,point)
            if result['grades']['dl']!='C':
                continue
            assert points(result)[:2]==point
            changes[mode]=dict(witness=q,result=result)
    if not changes:
        return None
    return {k:job[k] for k in ('id','role','truth')}|dict(
        symbol=chart['symbol'],before=points(p),changes=changes)


def main():
    rows,results=accepted('development')
    trials=[]
    for r in rows:
        t=expected(next(c for c in r['reference']['cells'] if c['dim']=='dl'))
        trials.append(dict(id=r['id'],role='development',dataset=r['dataset'],
                           prediction=results[r['id']]['prediction'],truth=[list(t)]))
    roster=read(HERE/'独立定点完整裸图输入.json')
    archive=read(HERE/'独立定点自动验收.json')['results']
    for r in roster:
        k=r['prefix']['sha256']
        x=archive[k]
        ref=x['reference']
        w=[]
        for bar in ref['bars']:
            # Digest for this point is checked in the actual full propagation
            # replay. Preflight can compare on the already frozen time/side.
            w.append([bar-1,ref['side'],None,ref['dl']])
        trials.append(dict(id=k,role='supplementary',dataset=r['prefix']['dataset'],
                           prediction=x['research_replay'],truth=w))
    with ProcessPoolExecutor(6) as pool:
        data=[x for x in pool.map(examine,trials,chunksize=3) if x]
    n=Counter()
    for x in data:
        for mode,change in x['changes'].items():
            f=change['result']
            before=any((a,b)==tuple(x['before'][:2]) for a,b,_,g in x['truth'] if g=='C')
            after=any((a,b)==points(f)[:2] and g=='C' and (c is None or f['entry_sha']==c)
                      for a,b,c,g in x['truth'])
            outcome='gain' if after and not before else 'loss' if before and not after else 'still-wrong'
            n[x['role']+'/'+mode+'/'+outcome]+=1
    with (HERE/'反向事件逐例预检.json').open('x') as f:
        json.dump(dict(counts=dict(n),moves=data),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(n),flush=True)
    for x in data:
        print(x['symbol'],x['role'],x['before'][:2],
              [(a,z['witness']['at']+1) for a,z in x['changes'].items()],flush=True)


if __name__=='__main__':
    main()
