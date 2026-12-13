"""Trace the day-level veto at adjacent paid prices inside the same closed prefix."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from unittest.mock import patch

import numpy as np

from 窗口对照输入 import HERE
from 早期DL入力取证 import BASE, inputs, upstream
from 已验DL研究基线 import automatic, accepted
from 尾段形态初判候选 import result
from scripts.v3_benchmark.modular_v5.contracts import digest
from scripts.v3_benchmark.modular_v5.facts import plain


def day_margin(compute, coeff, bars, q, end):
    if not 0<=q<=end:
        return None
    daily=compute(bars,q,end)
    if daily is None:
        return None
    data=np.asarray(daily['arms']['成交量']['x'])
    return float((data-coeff['mean'])/coeff['scale'] @ np.asarray(coeff['coef'])+coeff['bias'])


def neighbors(bars,q,end):
    typical=median(b['High']-b['Low'] for b in bars[q:end+1])
    mid=lambda b:(b['Open']+b['Close'])/2
    center=mid(bars[q])
    # The earliest and latest anchors are immediate neighbors physically
    # traded in the same area. Do not skip intervening displaced bodies.
    kept=[q]
    for direction in (-1,1):
        j=q+direction
        while 0<=j<=end and abs(j-q)<=4 and abs(mid(bars[j])-center)<=typical:
            kept.append(j)
            j+=direction
    return sorted(kept)


def evidence(native,ctx,spans,counts,band,model,arm):
    judged=native(ctx,spans,counts,band,model,arm)
    if not judged['apply']:
        return judged,None
    q,end=judged['q'],judged['end']
    compute=native.__globals__['compute']
    bars=ctx.dataset['bars']
    local=[dict(at=a,day=bars[a]['time'][:10],margin=day_margin(compute,model,bars,a,end))
           for a in neighbors(bars,q,end)]
    stable=all(x['margin'] is None or x['margin']<=0 for x in local)
    return judged,dict(day=list(local),stable=stable,source_days=len({v['day'] for v in local}),
                       q=q,end=end,quotes=band,supports=judged['supports'])


def diagnostic(row):
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import fixed,grade_at,saved_heads
    chart=row['chart']
    at,side,stamp=row['point']
    from scripts.v3_benchmark.modular_v5.contracts import Context
    assert digest(Context.freeze(chart,at,side).dataset)==stamp
    native=fixed.market_veto
    with w.deps.threadpool_limits(limits=1):
        ctx,spans,counts,band=w.ty.bank.engine.observations(chart,at,side)
        auto_layers=w.ty.bank.engine
        baseline,why=evidence(native,ctx,spans,counts,band.facts.get('selected_band'),
                              auto_layers.volume,'成交量')
        key={k:v for k,v in row.items() if k!='chart'}
        if why is None:
            return plain(key|dict(activated=False))
        current=w.ty.engine.menu(chart)
        old=w.deps.at(w.ty.bank,chart,current,(at,side))
        patch_events=[]
        def contest(*params):
            fix_ctx=params[0]
            measured=native(*params)
            if measured['apply'] and fix_ctx.side==side and digest(fix_ctx.dataset)==stamp:
                patch_events.append(measured)
                return dict(measured,apply=False)
            return measured
        differing=not why['stable']
        run_choice=differing or row.get('manual_control',False)
        if run_choice:
            with patch.object(fixed,'market_veto',contest):
                new=w.deps.at(w.ty.bank,chart,current,(at,side))
        else:
            new=old
        ga,gb=(out['grades']['dl'] for out in (old,new))
        geometry=(grade_at(chart['bars'][:at+1],side,g,saved_heads())[0] for g in (ga,gb))
        return plain(key|dict(activated=True,why=why,raw=[ga,gb],geometry=list(geometry),
                    actual_hook_calls=len(patch_events)))


def main():
    source=list(inputs())
    rows,_=accepted('development')
    for r in rows:
        if r['dataset']['symbol']=='301153':
            ref=next(c for c in r['reference']['cells'] if c['dim']=='dl')
            point=(ref['at'],ref['side'],ref['input_sha'])
            source.append(dict(id=r['id'],chart=r['dataset'],point=point,
                prior=None,truth=ref['reference'],role='manual_control',market=r['dataset']['market'],
                symbol=r['dataset']['symbol'],manual_control=True))
    stats=defaultdict(Counter)
    trace=[]
    with ProcessPoolExecutor(6) as pool:
        work=[pool.submit(diagnostic,r) for r in source]
        for i,f in enumerate(as_completed(work),1):
            out=f.result()
            role='development' if out['role']=='development' else 'independent'
            if out['role']=='manual_control':
                role='timing_control'
            s=stats[role]
            s['n']+=1
            s['activated']+=out['activated']
            if out['activated']:
                trace.append(out)
                a,b=out['geometry']
                s['unstable']+=not out['why']['stable']
                s['changed']+=a!=b
                s['gains']+=a!=out['truth']==b
                s['losses']+=a==out['truth']!=b
                s['possible_auto_loss']+=a!=b and b!=out['truth']==out['prior']
                print(out['symbol'],role,out['truth'],out['prior'],out['raw'],out['geometry'],
                      out['why']['stable'],[round(x['margin'],2) if x['margin'] is not None else None
                     for x in out['why']['day']],flush=True)
            if i%40==0 or i==len(work):
                print('Progress',i,len(work),flush=True)
    with (HERE/'成交日否决同段稳定性技术对照.json').open('x') as f:
        json.dump(dict(stats=stats,active=trace,code=sha256(Path(__file__).read_bytes()).hexdigest()),f,
                   ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in stats.items()},flush=True)


if __name__=='__main__':
    main()
