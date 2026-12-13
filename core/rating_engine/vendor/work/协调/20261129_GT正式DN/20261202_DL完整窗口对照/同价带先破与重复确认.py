"""Separate the earlier same-price launch from a later confirmation without a reset."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from 已验DL研究基线 import HERE, BASE, accepted, automatic
from 成交日否决的同段稳定性 import evidence, upstream
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain
from 尾段形态初判候选 import result
from 收线右侧时间对照 import inputs as supplemental


def paid_crossings(chart,selected,side,band):
    sign=1 if side=='long' else -1
    if not band:
        return []
    low,high=sorted(sign*p for p in band)
    bars=chart['bars'][:selected+1]
    last=bars[-1]
    if not (sign*last['Open']<=low<high<sign*last['Close']):
        return []
    positions=[]
    left=max(99,selected-89)
    far='Low' if side=='long' else 'High'
    for at in range(left,selected-1):
        first=bars[at]
        origin=sign*first['Open']
        if not origin<=low<high<sign*first['Close']:
            continue
        if any(sign*bar[far]<=origin for bar in bars[at+1:]):
            continue
        # Price can return below the numerical band without negating the
        # actual earlier launch. Repeated entry into the band is observable.
        if not any(sign*x['Close']<=low for x in bars[at+1:selected]):
            continue
        positions.append(at)
    return positions


def marketplace(rows):
    with ProcessPoolExecutor(6) as pool:
        cases=[]
        for f in as_completed([pool.submit(screen,r) for r in rows]):
            answer=f.result()
            if answer:
                cases.append(answer)
    return cases


def screen(row):
    w=upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import fixed
    chart=row['chart']
    selected,side,_=row['point']
    native=fixed.market_veto
    with w.deps.threadpool_limits(limits=1):
        engine=w.ty.bank.engine
        natural,spans,counts,basis=engine.observations(chart,selected,side)
        band=basis.facts.get('selected_band')
        initial=spans['selected_structure']
        picks=paid_crossings(chart,selected,side,band)
        if not picks:
            return None
        menu=w.ty.engine.menu(chart)
        available={tuple(menu['coords'][idx][:2]):i+1 for i,idx in enumerate(menu['order'])}
        pairs=[]
        for at in picks:
            if (at,side) not in available:
                continue
            ctx,spans,counts,pos=engine.observations(chart,at,side)
            other=pos.facts.get('selected_band')
            if other is None or any(abs(x-y)>1e-9 for x,y in zip(other,band,strict=True)):
                continue
            parent=spans['selected_structure']
            same=bool(initial and parent and parent[0]==initial[0])
            unchanged,observation=evidence(native,ctx,spans,counts,other,engine.volume,'成交量')
            pairs.append(dict(at=at,menu_rank=available[at,side],band=band,parent=parent,
                              same_parent=same,daily=observation,sha=digest(ctx.dataset)))
        if pairs:
            origin=row['chart']['symbol']
            return plain(dict(id=row['id'],symbol=origin,scope=row['scope'],point=row['point'],
                            label=row['label'],selected_parent=initial,pairs=pairs))
    return None


def main():
    rows,ratings=accepted('development')
    train=[]
    for r in rows:
        card=ratings[r['id']]['prediction']
        ref=next(c for c in r['reference']['cells'] if c['dim']=='dl')
        if card['grades']['dl']=='S':
            train.append(dict(id=r['id'],chart=r['dataset'],point=BASE.points(card),
                              label=(ref['at'],ref['side'],ref['reference']),scope='development'))
    sample=[dict(id=r['id'],chart=r['chart'],point=r['old'],label=r['label'],scope=r['scope'])
            for r in supplemental() if r['scope']!='development']
    out=marketplace(train+sample)
    stats=defaultdict(Counter)
    for r in train+sample:
        stats[r['scope']]['n']+=1
    for row in out:
        s=stats[row['scope']]
        s['same_band']+=1
        agrees=[r for r in row['pairs'] if r['same_parent']]
        s['same_parent']+=bool(agrees)
        diagnostics=[r for r in agrees if r['daily'] and not r['daily']['stable']]
        s['daily_disagreement']+=bool(diagnostics)
        s['supports_label']+=any(r['at']==row['label'][0] for r in diagnostics)
        s['nomination_on_correct']+=bool(diagnostics) and row['point'][:2]==row['label'][:2]
        print(row['symbol'],row['scope'],row['point'][:2],row['label'][:2],
              [(r['at'],r['menu_rank'],r['same_parent'],bool(r['daily'] and not r['daily']['stable'])) for r in row['pairs']],
              flush=True)
    with (HERE/'同价带先破与重复确认预检.json').open('x') as f:
        json.dump(dict(stats=stats,rows=out,code=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in stats.items()},flush=True)


if __name__=='__main__':
    main()
