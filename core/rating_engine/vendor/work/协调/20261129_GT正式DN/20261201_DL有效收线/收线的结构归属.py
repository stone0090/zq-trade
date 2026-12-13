"""Compare terminal paid-price crosses before and after loss of the older event's footing."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
PRE=HERE.parent/'20261201_DL整理归属'
sys.path.insert(0,str(PRE))
from 反向事件晚收线 import accepted,expected,points,read,runtime
from scripts.v3_benchmark.modular_v5.facts import plain


def terminal_facts(bars,old_at,old_side,new_side):
    end=len(bars)-1
    if old_at is None or old_side not in ('long','short') or not (32<=old_at<end-2):
        return {}
    start=max(0,end-100)
    data=bars[start:end+1]
    o,h,l,c=np.asarray([[v[k] for k in ('Open','High','Low','Close')] for v in data]).T
    n=len(data)-1
    a=old_at-start
    s=1 if new_side=='long' else -1
    old=1 if old_side=='long' else -1
    paid=(o+c)/2
    unit=float(np.median((h-l)[-17:-1]))
    if unit<=0 or s*(c[n]-o[n])<unit/2:
        return {}
    # Study the previous eight completed bars. Prices leading into the
    # terminal bar can test the rail without their wicks defining it.
    q=n-8
    prices=s*c[q:n]
    traded=s*paid[q:n]
    rail=max(np.max(prices),np.max(traded))
    if s*c[n]<=rail:
        return {}
    contacts=np.flatnonzero(np.maximum(s*o[q:n],s*c[q:n])>=rail-unit)
    if len(contacts)<2:
        return {}
    if contacts[-1]-contacts[0]<2:
        return {}
    if np.min(s*paid[q:n])<=rail-unit/2:
        result=dict(at=end,new_side=new_side,rail=float(s*rail),contact_k=tuple(int(q+k+start) for k in contacts),
                    unit=unit,margin=float(s*c[n]-rail),scope='completed_nearby_bodies')
    else:
        return {}
    options={'paid-cross':result}
    if a<8:
        return options
    base=old*float(o[a])
    depth=old*c[a]-base
    if depth<=0:
        return options
    floor=base-unit/4
    later=old*c[a+1:n]
    physical=old*paid[a+1:n]
    erased=(later<floor)&(physical<floor)
    take=np.flatnonzero(erased[:-1]&erased[1:])
    if not len(take):
        return options
    first_loss=int(a+1+take[0])
    # Require price to have meaningfully moved through the older starting price
    # before treating market action as a separately observable episode.
    if np.min(later)<base-unit and first_loss+3<=n:
        options['earlier-origin-lost']=result|dict(previous_base=float(old*base),
                         earlier_direction=old_side,loss_start=first_loss+start,
                         loss_depth=float(base-np.min(later)))
    return options


def roster():
    rows,results=accepted('development')
    for r in rows:
        ref=expected(next(c for c in r['reference']['cells'] if c['dim']=='dl'))
        yield dict(role='development',id=r['id'],chart=r['dataset'],
                   previous=results[r['id']]['prediction'],refs=((ref[0],ref[1],ref[2],ref[3]),))
    charts=read(PRE/'独立定点完整裸图输入.json')
    old=read(PRE/'独立定点自动验收.json')['results']
    for r in charts:
        key=r['prefix']['sha256']
        v=old[key]
        f=v['reference']
        yield dict(role='separate-ref',id=key,chart=r['prefix']['dataset'],
                   previous=v['research_replay'],refs=tuple((b-1,f['side'],None,f['dl']) for b in f['bars']))
    charts=read(PRE/'同向末根裸图输入.json')
    old={r['symbol']:r for r in read(PRE/'同向末根原行情验收.json')}
    for r in charts:
        v=old[r['symbol']]
        f=v['reference']
        yield dict(role='same-side-ref',id=r['prefix']['sha256'],chart=r['prefix']['dataset'],
                   previous=v['research_replay'],refs=((f['at']-1,f['side'],None,f['dl']),))


def measure(r):
    w=runtime()
    m=r['chart']
    p=r['previous']
    at,side,prefix=points(p)
    b=list(m['bars'])
    end=len(b)-1
    close=b[-1]['Close']
    opening=b[-1]['Open']
    if end<34 or at is None or at>=end-2 or close==opening:
        return dict(modes={})
    new_side='long' if close>opening else 'short'
    modes=terminal_facts(b,at,side,new_side)
    if not modes:
        return dict(modes={})
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(m)
        coord=(end,new_side)
        ranked={tuple(menu['coords'][k][:2]):n for n,k in enumerate(menu['order'],1)}
    for entry in modes.values():
        entry['published_candidate']=coord in ranked
        entry['menu_rank']=ranked.get(coord)
    return plain(dict(modes=modes,from_=dict(at=at,side=side,sha=prefix,grade=p['grades']['dl'])))


def main():
    rows=list(roster())
    choices=[]
    counts=Counter()
    with ProcessPoolExecutor(6) as p:
        results=p.map(measure,rows,chunksize=5)
        for r,e in zip(rows,results,strict=True):
            counts[r['role']+'/n']+=1
            if not e['modes']:
                continue
            outcomes={}
            before=any((r['previous']['bar'],r['previous']['direction'])==tuple(ref[:2]) for ref in r['refs'])
            for mode,f in e['modes'].items():
                key=r['role']+'/'+mode
                after=any((f['at'],f['new_side'])==tuple(ref[:2]) for ref in r['refs'])
                if f['published_candidate']:
                    flag='gain' if after and not before else 'loss' if before and not after else 'unchanged'
                else:
                    flag='pool-failure'
                counts[key+'/'+flag]+=1
                outcomes[mode]=flag
            choices.append(dict(symbol=r['chart']['symbol'],id=r['id'],role=r['role'],
                                refs=r['refs'],outcomes=outcomes,**e))
    with (HERE/'收线归属预检.json').open('x') as f:
        json.dump(dict(counts=counts,choices=choices),f,ensure_ascii=False,indent=2,allow_nan=False)
    print(dict(counts))
    print([(r['symbol'],r['outcomes']) for r in choices])


if __name__=='__main__':
    main()
