"""Independent onset benchmark and one fixed TY candidate feature experiment."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import Context,digest
from .onset import locate
from .dn import measure as dn_facts

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_entry_events import measure_entry
from v5_terminal_localizer import window_rows
from v5_terminal_span import measure as old_ty


def feature_block(context, span):
    r=locate(context,span);bars=context.dataset['bars'];a,b=span
    unit=max(float(np.median([v['High']-v['Low'] for v in bars[max(0,a-35):a]])),1e-8)
    if r['launch'] is None:return [0.,2.,context.at-b,0.,0.,0.,0.]
    k=r['launch'];sign=1 if context.side=='long' else -1
    extreme=max(sign*v['High' if sign==1 else 'Low'] for v in bars[k:])
    inspected=r['inspected'][-1]
    return [1.,len(r['gap']),r['confirmation_length'],inspected['body']/unit,
            inspected['departure']/unit,sum(sign*(v['Close']-v['Open']) for v in bars[k:])/unit,
            (extreme-sign*bars[-1]['Close'])/unit]


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'TY启动衔接'
    if not (dest/'spec.json').exists():raise ValueError('Freeze experiment spec first')
    meta={m['n']:m for m in read(study/'manifest.json')};market=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json')
    cells=read(study/'full-visits-cells.json');ty_cells={c['n']:c for c in cells if c['dim']=='ty'}
    spans={int(n):[int(a),int(b)] for n,a,b in [line.split() for line in
        (trial/'整理中断与承接/有出处的小区间.tsv').read_text().splitlines()]}
    old_coords={r['n']:r for r in read(trial/'整理中断与承接/候选排序坐标回放.json')['rows']}
    charts=[]
    for n,span in spans.items():
        c=ty_cells[n];ctx=Context.freeze(market[str(n)],c['at'],c['side'])
        assert digest(ctx.dataset)==c['input_sha']==old_coords[n]['sha']
        opts=window_rows(ctx.dataset['bars'],ctx.side)
        enriched=[[*map(float,x),*feature_block(ctx,[a,b])] for a,b,_,x in opts]
        charts.append(dict(n=n,context=ctx,options=opts,x=enriched,reference=span,
            profile=profiles[str(n)]['profile'],cluster=meta[n]['cluster'],split=meta[n]['split']))
    predictions={};training={}
    for name in sorted({r['profile'] for r in charts}):
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        xx=[];yy=[];ww=[];identities=set();train_cases=[]
        for r in charts:
            if r['split']!='development' or r['cluster'] not in allowed:continue
            ctx=r['context'];a,b=r['reference'];identity=(ctx.dataset['symbol'],ctx.dataset['bars'][a]['time'],ctx.dataset['bars'][b]['time'],ctx.side)
            if identity in identities:continue
            identities.add(identity)
            hits=[[a,b]==r['reference'] for a,b,_,x in r['options']]
            if not any(hits):continue
            xx.extend(r['x']);yy.extend(hits);ww.extend(.5 if hit else .5/(len(hits)-1) for hit in hits)
            train_cases.append(r['n'])
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.5,max_iter=750,random_state=711)).fit(
            xx,yy,logisticregression__sample_weight=ww)
        joblib.dump(dict(model=model,train_clusters=sorted(allowed),cases=train_cases,
            spec_sha=digest(read(dest/'spec.json'))),dest/f'{name}.joblib')
        training[name]=dict(cases=len(train_cases),clusters=len({meta[n]['cluster'] for n in train_cases}))
        for r in charts:
            if r['profile']!=name:continue
            assert r['cluster'] not in allowed
            i=int(np.argmax(model.decision_function(r['x'])));ctx=r['context']
            predictions[r['n']]=dict(span=list(r['options'][i][:2]),context_key=ctx.key,
                 profile=name,input_sha=digest(ctx.dataset))
    save(dest/'market_predictions.json',predictions)
    stats=defaultdict(Counter);changes=[]
    for r in charts:
        n=r['n'];old=old_coords[n]['supervised'];new=predictions[n]['span'];ref=r['reference']
        x=old==ref;y=new==ref
        for scope in ('all',r['split']):
            stats[scope].update(cases=1,old_exact=x,new_exact=y,gain=y and not x,loss=x and not y,
                old_within_one=max(abs(a-b) for a,b in zip(old,ref))<=1,
                new_within_one=max(abs(a-b) for a,b in zip(new,ref))<=1)
        changes.append(dict(n=n,split=r['split'],old=old,new=new,reference=ref,old_hit=x,new_hit=y))
    save(dest/'coordinate_score.json',dict(stats=stats,training=training,rows=changes))
    ledger=read(out/'onset_reference_ledger.json')['rows'];onset_stats=defaultdict(Counter);onset_rows=[]
    for r in ledger:
        n=r['n'];ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert digest(ctx.dataset)==r['input_sha']
        old=ctx.at-int(measure_entry(ctx.dataset['bars'],ctx.side)['proposal_bars'])+1
        observed=old_ty(ctx.dataset['bars'],ctx.side)
        arms=dict(legacy_heuristic=old,given_ty=locate(ctx,r['ty'])['launch'],
                  legacy_machine_ty=locate(ctx,observed['span'])['launch'],
                  new_machine_ty=locate(ctx,predictions[n]['span'])['launch'])
        physical=dn_facts(ctx,r['ty'],r['launch'])
        for arm,k in arms.items():
            for scope in ('all',r['split']):
                if r['status']=='explicit_first_launch':
                    onset_stats[arm+'/'+scope].update(total=1,correct=k==r['launch'],missing=k is None)
                else:onset_stats[arm+'/'+scope].update(ambiguous=1,within_accepted=k in r['alternative'])
        onset_rows.append(dict(n=n,split=r['split'],reference=r['launch'],status=r['status'],arms=arms,
                              physical=physical.facts,legacy_ty=observed['span'],new_ty=predictions[n]['span']))
    save(dest/'onset_score.json',dict(stats=onset_stats,rows=onset_rows,
        caveat='Given TY tests launch logic only; all labels were already exposed. 29 exact-reference cases and one ambiguous case are separate.'))
    print('TY',dict(stats));print('onset',dict(onset_stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
