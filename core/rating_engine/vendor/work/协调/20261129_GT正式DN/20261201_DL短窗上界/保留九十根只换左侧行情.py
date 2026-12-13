"""Test whether a wide-window measurement survives changing only much earlier history."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json

from 连续成交层的上界 import HERE,from_development,from_supplementary
from 研究行情入口 import runtime


ARMS=(24,48,72)


def observe(r):
    if r['prior']!='S':
        return None
    at,side,_=r['entry']
    q=r['e']-89
    if q<max(ARMS)+3:
        return None
    w=runtime()
    from scripts.v3_benchmark.modular_v5.facts import plain
    ds=r['chart']
    sizes={}
    ranges={}
    with w.deps.threadpool_limits(limits=1):
        for n in ARMS:
            a=q-n
            bars=ds['bars'][a:at+1]
            assert a<q and q<=r['e']<at
            assert bars[at-a]['time']==ds['bars'][at]['time']
            chart={**ds,'bars':bars,'cutoff':bars[-1]['time']}
            if 'start' in chart:
                chart['start']=bars[0]['time']
            ctx,spans,counts,_=w.ty.engine.observations(chart,at-a,side)
            assert ctx.dataset['bars'][-1]['time']==ds['bars'][at]['time']
            # Count from each proposed start through the same confirmed right
            # edge. A proposal that ends later does not get extra bars.
            widths={k:(r['e']-(v[0]+a)+1 if v and v[0]+a<=r['e'] else 0)
                    for k,v in spans.items()}
            sizes[n]=widths
            ranges[n]=counts
    test={f'cap_{n}':max(sizes[n].values())<90 for n in ARMS}
    test['cap_all']=all(test.values())
    test['main_all']=all(value.get('selected_structure',0)<90 for value in sizes.values())
    return plain({k:r[k] for k in ('id','role','truth','entry')}|
        dict(symbol=ds['symbol'],tested=test,ages=sizes,uncorrected=ranges))


def main():
    data=[*from_development(),*from_supplementary()]
    with ProcessPoolExecutor(6) as pool:
        results=[r for r in pool.map(observe,data,chunksize=4) if r]
    n=Counter()
    for result in results:
        level=result['role']
        n[level+'/eligible']+=1
        for arm,active in result['tested'].items():
            if active:
                status='gain' if result['truth']=='C' else 'loss' if result['truth']=='S' else 'unscored'
                n[f'{level}/{arm}/{status}']+=1
    with (HERE/'固定九十根左侧对照.json').open('x') as f:
        json.dump(dict(counts=dict(n),cases=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(n),flush=True)


if __name__=='__main__':
    main()
