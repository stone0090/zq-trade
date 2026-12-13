from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
STUDY=ROOT.parents[1]
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.pt_market_input import PTMarketInput
from scripts.v3_benchmark.modular_v5 import research_runtime
from v5_momentum_bodies import price_facts

def read(path):
    return json.loads(path.read_text())

def mark(ctx,first,prices):
    bars=ctx.dataset['bars']
    if first!=ctx.at:
        return dict(status='多根')
    sign=1 if ctx.side=='long' else -1
    prior=sign*bars[-2]['Close'];close=sign*bars[-1]['Close']
    crossed=[]
    for label,price in prices:
        eps=max(abs(price),1)*2e-7
        if prior<=sign*price+eps and close>sign*price+eps:
            crossed.append((sign*price,label))
    if not crossed:
        return dict(status='缺新过线')
    edge,label=max(crossed)
    extreme=sign*bars[-1]['High' if sign==1 else 'Low']
    retained=close-edge;returned=extreme-close
    return dict(status='可测',edge=sign*edge,role=label,advance=retained,giveback=returned,
                signal=retained+max(abs(edge),1)*2e-7<returned)

def observed_prices(ctx,first,center,span):
    if center is None or not span or not 0<=span[0]<=span[1]<first:
        return []
    bars=ctx.dataset['bars'][span[0]:span[1]+1]
    prices=[('center',center)]
    cap=max(b['High'] for b in bars) if ctx.side=='long' else min(b['Low'] for b in bars)
    if (cap-center)*(1 if ctx.side=='long' else -1)>0:
        prices.append(('outer',cap))
    return prices

def main():
    meta={str(r['n']):r for r in read(STUDY/'manifest.json')}
    profiles=read(STUDY/'learned-events.json')
    market=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    old=read(ROOT/'77例支线的LK价位对齐与SF父窗独立组装/含中间调用核查的自动182例.json')
    archive=read(ROOT/'LK市场父窗绑定实际价带/context_facts.json')
    given={r['n']:r for r in read(ROOT/'DN三根内首次收过指定边界/复核角色后的正式计分.json')['rows']}
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):
        cells[str(c['n'])].append(c)
    service=PTMarketInput();models={};cached={};refs=[];rows=[];summary=defaultdict(Counter)
    def get(n,at,side,sha):
        key=f'{n}/{at}_{side}'
        ctx=Context.freeze(market[n],at,side)
        assert digest(ctx.dataset)==sha
        if key in cached:return ctx,cached[key]
        first=price_facts(ctx.dataset['bars'],side)['start']
        if key in archive:
            v=archive[key];assert v['context_key']==ctx.key
            pc=v['facts'].get('price_context') or {}
            center=pc.get('selected_center');span=v['spans'].get('reaction_window')
        else:
            f=profiles[n]['profile']
            if f not in models:models[f]=research_runtime.load(STUDY,f).pt
            assert meta[n]['cluster'] not in models[f]['train_sources']
            v=service.produce(ctx,models[f]['selector'])
            center=v.facts.get('selected_center');span=v.spans.get('reaction_window')
        prices=observed_prices(ctx,first,center,span)
        z=dict(sha=sha,first=first,prices=prices,span=span,market=mark(ctx,first,prices),center=mark(ctx,first,prices[:1]))
        cached[key]=z
        return ctx,z
    for n,p in old.items():
        for c in cells[n]:
            if c['dim']!='dn':continue
            ctx,z=get(n,c['at'],c['side'],c['input_sha']);g=given[int(n)]
            prices=[(a['role'],a['quote_price']) for a in g['arms']['given']]
            zn=mark(ctx,z['first'],prices)
            refs.append(dict(n=int(n),split=meta[n]['split'],cluster=meta[n]['cluster'],ref=c['reference'],
                             given=zn,**z))
        ctx,z=get(n,p['bar'],p['direction'],p['entry_sha'])
        for arm in ('market','center'):
            grade=p['grades']['dn'];new='A' if grade=='S' and z[arm].get('signal') else grade
            def hits(word):
                return [(ctx.at,ctx.side,p['entry_sha'],word if c['dim']=='dn' else p['grades'][c['dim']])==
                        (c['at'],c['side'],c['input_sha'],c['reference']) for c in cells[n]]
            before,after=hits(grade),hits(new)
            rows.append(dict(n=int(n),at=ctx.at,side=ctx.side,arm=arm,split=meta[n]['split'],old=grade,new=new,old_exact=all(before),new_exact=all(after),
                             old_flat=sum(before),new_flat=sum(after),**z))
            for s in ('all',meta[n]['split']):
                summary[arm+'/'+s].update(n=1,old_exact=int(all(before)),exact=int(all(after)),flat=sum(after),changed=int(new!=grade))
    print(dict(summary))
    print('changes',[(r['n'],r['arm'],r['old_exact'],r['new_exact']) for r in rows if r['new']!=r['old']])
    for arm in ('market','center','given'):
        print(arm,[(r['n'],r['ref'],r[arm].get('signal')) for r in refs if r[arm]['status']=='可测'])
    assert len(refs)==30 and all(summary[a+'/all']['old_exact']==79 for a in ('market','center'))
    out=dict(summary=summary,refs=refs,rows=rows)
    (HERE/'已越价位与两侧距离逐例.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':
    main()
