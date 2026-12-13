"""Trace all historical C vetoes at the same automatic coordinate and isolate one at a time."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
OUTER=HERE.parent/'20261201_DL外沿共用'
sys.path.insert(0,str(OUTER))
from 两次被拒的启动外沿 import sources_with_fixed_reference,read
from 成交中心的留存 import runtime
from scripts.v3_benchmark.modular_v5.facts import plain


def source():
    target={r['id']:r for r in read(OUTER/'截取前后分类与覆盖回执.json')}
    picked=list(r for r in sources_with_fixed_reference() if r['id'] in target)
    assert len(picked)==len(target)==5
    return picked


def trace_row(row):
    w=runtime()
    import 固定行情入口的六维输出 as stage
    from 未完成外沿试探的研究入口 import grade_at,saved_heads

    at,side,sha=row['entry']
    q=row['e']-89
    facts=dict()
    results={}
    for name,start,stop in (('full',0,len(row['chart']['bars'])-1),
                            ('q40',q-40,at)):
        chart=row['chart']
        bars=[{**b,'id':i} for i,b in enumerate(chart['bars'][start:stop+1])]
        market={**chart,'bars':bars,'cutoff':bars[-1]['time']}
        if start and 'start' in market:
            market['start']=bars[0]['time']
        t=at-start
        point=(t,side)
        ctx=w.deps.Context.freeze(market,*point)
        stamp=w.deps.digest(ctx.dataset)
        assert stamp==sha if not start else bars[t]['time']==chart['bars'][at]['time']
        assert w.deps.digest(ctx.dataset)==stamp
        with w.deps.threadpool_limits(limits=1):
            menu=w.ty.engine.menu(market)

        raw={key:getattr(stage,key) for key in ('market_veto','early_witness','check',
                                                 'rate_dl_with_quotes','rate171')}
        trip=stage.trip_module.assess
        boundary=stage.boundary.at_boundary
        memo={}
        with ExitStack() as stack:
            def watch_trip(*args,**kwargs):
                v=trip(*args,**kwargs)
                memo.setdefault('trip',[]).append(v)
                return v

            def watch_boundary(*args,**kwargs):
                v=boundary(*args,**kwargs)
                memo.setdefault('earliest_boundary',[]).append(v is not None)
                return v

            def observe(key):
                def monitored(*args,**kwargs):
                    v=raw[key](*args,**kwargs)
                    if key in ('rate_dl_with_quotes','rate171'):
                        info={'prior':args[2],'out':v}
                        if key=='rate171':
                            o=raw[key].__globals__.get('observe')
                            if o is not None:
                                info['boundary']=o(args[0]['bars'],args[1])
                    else:
                        info=v
                    memo.setdefault(key,[]).append(info)
                    return v
                return monitored

            stack.enter_context(patch.object(stage.trip_module,'assess',watch_trip))
            stack.enter_context(patch.object(stage.boundary,'at_boundary',watch_boundary))
            for key in raw:
                stack.enter_context(patch.object(stage,key,observe(key)))
            with w.deps.threadpool_limits(limits=1):
                output=w.deps.at(w.ty.bank,market,menu,point)
                assert (output['bar'],output['direction'],output['entry_sha'])==(t,side,stamp)
                geometry,flags=grade_at(bars[:t+1],side,output['grades']['dl'],saved_heads())
        facts[name]=memo
        results[name]=dict(base=output['grades']['dl'],geometry=geometry,flags=flags)
        if name!='full':
            continue

        def check_isolated(inert):
            assert inert is not None
            with inert,w.deps.threadpool_limits(limits=1):
                r=w.deps.at(w.ty.bank,market,menu,point)
                assert (r['bar'],r['direction'],r['entry_sha'])==(t,side,stamp)
                g,f=grade_at(bars[:t+1],side,r['grades']['dl'],saved_heads())
                return {'base':r['grades']['dl'],'geometry':g,'flags':f}

        toggles={}
        if any(x['veto'] for x in memo.get('trip',[])):
            toggles['external_trip']=patch.object(stage.trip_module,'assess',
                lambda *x,**y:{**trip(*x,**y),'veto':False})
        if any(v['apply'] for v in memo.get('market_veto',[])):
            toggles['all_long_windows']=patch.object(stage,'market_veto',
                lambda *x,**y:{**raw['market_veto'](*x,**y),'apply':False})
        if any(x.get('body',{}).get('apart') for x in memo.get('check',[])):
            toggles['two_closes']=patch.object(stage,'check',return_value={'body':{'apart':False}})
        if any(v['out']!=v['prior'] for v in memo.get('rate171',[])):
            toggles['original_boundary']=patch.object(stage,'rate171',lambda a,b,c:c)
        if any(v['out']!=v['prior'] for v in memo.get('rate_dl_with_quotes',[])):
            toggles['quote_review']=patch.object(stage,'rate_dl_with_quotes',lambda a,b,c,*x:c)
        if any(memo.get('earliest_boundary',[])):
            toggles['boundary_head']=patch.object(stage.boundary,'at_boundary',return_value=None)
        results['without']={key:check_isolated(p) for key,p in toggles.items()}
    return plain(dict(symbol=row['chart']['symbol'],role=row['role'],reference=row['truth'],
                      prior=row['prior'],sha=sha,entry=row['entry'],end=row['e'],id=row['id'],
                      facts=facts,results=results))


def main():
    items=source()
    with ProcessPoolExecutor(5) as pool:
        result=list(pool.map(trace_row,items))
    with (HERE/'五例实价门禁消融.json').open('x') as f:
        json.dump(result,f,ensure_ascii=False,allow_nan=False,indent=2)
    for r in result:
        print(r['symbol'],r['reference'],r['results'],flush=True)


if __name__=='__main__':
    main()
