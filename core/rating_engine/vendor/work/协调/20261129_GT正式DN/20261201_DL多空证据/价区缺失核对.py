"""Hold the official entry fixed and test signed price evidence for DL."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
import json
import sys

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'20261201_DL同段根数'
sys.path.insert(0,str(BASE))

from 训练取证 import runtime, read
from 冻结评测 import points, expected


def market_band(ctx, window, end):
    """Price reached by the active event, before trusting a machine window's age."""
    if window is None or end<90:
        return None
    start,last=window
    last=min(end,last)
    if last-start<3:
        return None
    bars=ctx.dataset['bars']
    sign=1 if ctx.side=='long' else -1
    high=[sign*b['High' if sign==1 else 'Low'] for b in bars]
    low=[sign*b['Low' if sign==1 else 'High'] for b in bars]
    close=[sign*b['Close'] for b in bars]
    unit=median(hi-lo for hi,lo in zip(high[end-31:end+1],low[end-31:end+1]))
    if unit<=0:
        return None
    reached=max(high[end+1:])
    # A closed swing pivot is available only after its two neighbours on either side.
    # A repeated price is a candidate only if price has actually moved away between visits.
    peaks=[i for i in range(max(start,2),last-1) if high[i]==max(high[i-2:i+3])
           and max(high[i-2],high[i-1],high[i+1],high[i+2])>min(low[i-2:i+3])]
    candidates=[]
    for i in peaks:
        quote=high[i]
        if quote>reached+unit/2 or quote<median(close[start:last+1]):
            continue
        for j in peaks:
            if j>=i-1 or abs(high[j]-quote)>unit/2:
                continue
            if min(low[j+1:i])>=quote-unit:
                continue
            # A prior close held a full unit beyond the candidate level invalidates
            # its use as an unbroken earlier pressure price.
            if any(min(a,b)>quote+unit for a,b in zip(close[j:last],close[j+1:last+1])):
                continue
            candidates.append((abs(quote-reached),-i,quote,j,i))
    if not candidates:
        return None
    _,_,price,a,b=min(candidates)
    actual=sign*price
    return {'selected_center':actual,'selected_band':[actual-unit/2,actual+unit/2],
            'unit':unit,'launch_hypothesis':end+1,'witness':[a,b]}


def part(rows):
    worker=runtime()
    from scripts.v3_benchmark.modular_v5 import dl_same_band_bridge as bridge
    from scripts.v3_benchmark.modular_v5.contracts import Context, ModuleResult
    from 未完成外沿试探的研究入口 import fixed
    from scripts.v3_benchmark.modular_v5.facts import plain
    from types import SimpleNamespace
    engine=worker.ty.engine
    out=[]
    with worker.deps.threadpool_limits(limits=1):
        for r,d in rows:
            m,p,t=r['dataset'],r['live']['prediction'],d['truth']
            at,side,sha=points(p)
            ctx,spans,counts,old=engine.observations(m,at,side)
            assert worker.deps.digest(ctx.dataset)==sha
            assert spans==d['auto']['spans'] and counts==d['auto']['counts']
            end=d['auto']['end']
            got=market_band(ctx,spans['selected_structure'],end)
            original=fixed.market_veto(ctx,spans,counts,old.facts.get('selected_band'),engine.volume,'成交量')
            if got:
                band=ModuleResult('dl',ctx.key,'market_dl_pivot_proposal_v1','measured',
                                  got,{'parent':spans['selected_structure']}).validate(ctx)
                measured=bridge.measure(ctx,band)
                recalc=fixed.market_veto(ctx,spans,counts,got['selected_band'],engine.volume,'成交量')
                if original['apply']!=recalc['apply']:
                    got['transition']=[original,recalc]
                got['bridge']=measured.facts
            out.append(plain({'symbol':m['symbol'],'market':m['market'],'side':side,'id':r['id'],
                        'entry':sha,'evidence':got,'original_band':old.facts.get('selected_band'),
                        'scope':r['sample'],'truth':t['reference'],'prior_dl':p['grades']['dl'],
                        'aligned':points(p)==expected(t)[:3],'count':counts['selected_structure']}))
    return out


def main(workers):
    rows=read(BASE/'development-冻结输入.json')
    details={r['id']:read(BASE/'development-实际结构'/f"{r['id']}.json") for r in rows}
    # Carry both directions through the same producer to check coverage symmetry.
    batch=[(r,details[r['id']]) for r in rows]
    output=[]
    with ProcessPoolExecutor(workers) as pool:
        for subset in pool.map(part,[batch[i::workers] for i in range(workers)]):
            output.extend(subset)
    assert len(output)==188
    metrics=Counter()
    for row in output:
        p=row['evidence']
        metrics[(row['side'],'n')]+=1
        metrics[(row['side'],'source_has_price')]+=bool(row['original_band'])
        metrics[(row['side'],'market_has_price')]+=bool(p)
        metrics[(row['side'],'veto_changed')]+=bool(p and p.get('transition'))
        metrics[(row['side'],'bridge')]+=bool(p and p.get('bridge',{}).get('policies',{}).get('body_bridge',{}).get('supports_bridge'))
    report=dict(metrics={'/'.join(k):v for k,v in metrics.items()},rows=output)
    with (ROOT/'开发价区单因素.json').open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(report['metrics'],flush=True)
    for x in output:
        if x['evidence'] and x['evidence'].get('transition'):
            print(x['symbol'],x['side'],x['prior_dl'],x['truth'],x['aligned'],flush=True)


if __name__=='__main__':
    main(int(sys.argv[1]))
