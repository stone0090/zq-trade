"""Fixed agreement of three already trained, source-disjoint locator views."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime import load,predict,ResearchBundle
from .locator_relative import MarketClock
from .clock_exact_audit import current_context_receipts

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_event_clock_detail import event_views


def choose(indices):
    if len(indices)!=3:raise ValueError('Exactly three fixed views required')
    counts=Counter(indices)
    return max(counts,key=counts.get) if max(counts.values())>=2 else indices[0]


def market_choice(dataset,bundle,heads):
    coords,views=event_views(dataset)
    selected=[int(bundle.original[0]['locator'].predict_proba(views['old'])[:,1].argmax())]
    selected.extend(int(heads[k].predict_proba(views[k])[:,1].argmax()) for k in ('entry','retrieval'))
    index=choose(selected)
    return coords,views['old'],index,selected


def run(study,source,out):
    dest=out/'入口三视角表决';read(dest/'spec.json');data=read(source/'读图行情.json')
    meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');trial=study/'V5/连续性核验'
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']))
    bundles={};heads={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        bundles[name]=load(study,name)
        heads[name]={k:joblib.load(trial/f'整理中断与承接/原始行情分档回放/{k}_detail_{name}.joblib') for k in ('entry','retrieval')}
    predictions={};traces={};matrices={}
    for m in meta:
        n=m['n'];name=profiles[str(n)]['profile'];b=baseline[str(n)];ds=data[str(n)]
        assert digest(ds)==m['sha'] and m['cluster'] not in bundles[name].original[0]['train_clusters']
        coords,X,index,selected=market_choice(ds,bundles[name],heads[name])
        assert coords[selected[0]][:2]==(b['bar'],b['direction'])
        predictions[str(n)]=dict(bar=coords[index][0],direction=coords[index][1])
        traces[str(n)]=dict(views=[list(coords[i][:2]) for i in selected],chosen=list(coords[index][:2]),profile=name,source_sha=m['sha'])
        matrices[n]=(X,index)
    save(dest/'market_predictions.json',predictions);save(dest/'market_trace.json',traces)
    # Only after clocks are frozen, use reference-bound receipts for scoring.
    receipts=current_context_receipts(study,out);cells=read(study/'full-visits-cells.json');by=defaultdict(list)
    for c in cells:by[c['n']].append(c)
    stats=defaultdict(Counter);expected={};changes=[]
    for m in meta:
        n=str(m['n']);b=baseline[n];a=predictions[n];clock=(a['bar'],a['direction']);old=(b['bar'],b['direction'])
        x=score_case(b,by[m['n']]);hits={c['dim']:clock==(c['at'],c['side']) and receipts[n][f"{c['at']}_{c['side']}"][c['dim']]==c['reference'] for c in by[m['n']]}
        expected[n]=hits
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(hits),old_exact=int(x['exact']),new_exact=int(all(hits.values())),
            old_flat=x['correct'],new_flat=sum(hits.values()),gain=int(all(hits.values()) and not x['exact']),loss=int(x['exact'] and not all(hits.values())),changed=int(clock!=old))
        if clock!=old:changes.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],old=old,new=clock,old_exact=x['exact'],new_exact=all(hits.values())))
    save(dest/'cached_score.json',dict(stats=stats,changes=changes));print('cached scores',dict(stats),flush=True)
    outputs={}
    for m in meta:
        n=str(m['n']);b=baseline[n];a=predictions[n];name=profiles[n]['profile']
        if (a['bar'],a['direction'])==(b['bar'],b['direction']):outputs[n]={**b,'replayed':False}
        else:
            X,index=matrices[m['n']];prob=np.column_stack((np.ones(len(X)),np.zeros(len(X))));prob[index]=[0,1]
            bundle=bundles[name];base={**bundle.original[0],'locator':MarketClock(X,prob)}
            wrapped=ResearchBundle((base,*bundle.original[1:]),bundle.stop,bundle.pt,name,'locator-consensus-trial')
            r=predict(dict(dataset=data[n],sha256=m['sha']),wrapped)
            assert (r['bar'],r['direction'])==(a['bar'],a['direction'])
            outputs[n]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
        assert score_case(outputs[n],by[m['n']])['hits']==expected[n]
    save(dest/'automatic_predictions.json',outputs);totals=defaultdict(Counter)
    for m in meta:
        n=str(m['n']);a=outputs[n];b=baseline[n];x=score_case(b,by[m['n']]);y=score_case(a,by[m['n']])
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(by[m['n']]),old_exact=int(x['exact']),new_exact=int(y['exact']),
            old_flat=x['correct'],new_flat=y['correct'],old_group=int(b['group']==m['group']),new_group=int(a['group']==m['group']),
            gain=int(y['exact'] and not x['exact']),loss=int(x['exact'] and not y['exact']),reused=int(not a['replayed']))
    save(dest/'automatic_score.json',dict(stats=totals,changes=changes));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
