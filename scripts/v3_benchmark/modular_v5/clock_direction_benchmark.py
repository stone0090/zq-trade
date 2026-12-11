"""One direction column; reuse exact verified old-clock fit provenance."""
import argparse
import hashlib
from pathlib import Path
from dataclasses import replace
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest,score_case
from .clock_direction_feature import enrich,FEATURE
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v8 import load,predict,VERSION
from .locator_relative import MarketClock
from .lk_ab_market_retention import score
from v3_event_locator import proposals


def run(study,source,out):
    dest=out/'入口显式候选方向';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));old_design=read(out/'入口连续外收单特征/training_designs.json');verified_design=read(out/'入口启动前原父窗长度/training_designs.json');verified_fit=read(out/'入口启动前原父窗长度/fit_verification.json');data={}
    for m in meta:
        key=str(m['n']);assert digest(market[key])==m['sha'];r=read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json");coords,X=proposals(market[key]);assert r['market_sha']==m['sha'] and [list(c) for c in coords]==r['coords'];np.testing.assert_array_equal(X,r['original16']);data[key]=(coords,X,enrich(coords,X))
    bundles={n:load(study,n) for n in old_design};heads={};fits={};designs={}
    for name,rows in old_design.items():
        b4=bundles[name].previous.previous.previous;allowed=set(b4.original[0]['train_clusters']);xx=[];zz=[];yy=[];ww=[];shorts=[]
        assert set(verified_fit[name]['train_clusters'])==allowed and verified_fit[name]['original65_tree_nodes_exact'] and verified_fit[name]['original_probabilities_exact']
        for r in rows:
            n=r['n'];assert by[n]['split']=='development' and by[n]['cluster']==r['source'] and r['source'] in allowed
            coords,X,Z=data[str(n)];assert [list(c) for c in coords]==r['coords'];xx.extend(X);zz.extend(Z);yy.extend(r['targets']);ww.extend(r['weights'])
            for c,y in zip(coords,r['targets']):
                if y and c[1]=='short':shorts.append(n)
        prior=verified_design[name];assert prior['original_training_order']==[r['n'] for r in rows]
        assert (prior['old16_sha'],prior['targets_sha'],prior['sample_weights_sha'])==(digest(np.asarray(xx).tolist()),digest(yy),digest(ww))
        original=b4.original[0]['locator'];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(original).fit(zz,yy,sample_weight=ww);joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),extra_feature=FEATURE),path)
        assert head.get_params()==original.get_params();heads[name]=head;designs[name]={**prior,'new17_sha':digest(np.asarray(zz).tolist()),'feature':FEATURE,'positive_short_cases':shorts}
        fits[name]=dict(cases=len(rows),rows=len(yy),source_groups=len({r['source'] for r in rows}),old325_tree_receipt_reused=True,old16_targets_weights_order_exact=True,positive_shorts=shorts,columns=[16,17],train_clusters=sorted(allowed));print('fit',name,'cases',len(rows),'short_positives',shorts,flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs);choices={}
    for m in meta:
        key=str(m['n']);name=profiles[key]['profile'];assert m['cluster'] not in fits[name]['train_clusters'];coords,X,Z=data[key];b4=bundles[name].previous.previous.previous;oldprob=b4.original[0]['locator'].predict_proba(X);j=int(oldprob[:,1].argmax());assert coords[j][:2]==(base[key]['bar'],base[key]['direction']);prob=heads[name].predict_proba(Z);i=int(prob[:,1].argmax());choices[key]=dict(bar=coords[i][0],direction=coords[i][1],old=list(coords[j][:2]),score=float(prob[i,1]),profile=name)
    save(dest/'market_clocks.json',choices);print('clocks sealed',sum((r['bar'],r['direction'])!=tuple(r['old']) for r in choices.values()),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        a=choices[key];old=base[key];same=(a['bar'],a['direction'])==(old['bar'],old['direction']);check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_clock'}
        else:
            name=a['profile'];b8=bundles[name];coords,X,Z=data[key];prob=heads[name].predict_proba(Z);b7=b8.previous;b5=b7.previous;b4=b5.previous
            altered4=replace(b4,original=({**b4.original[0],'locator':MarketClock(X,prob)},*b4.original[1:]));altered8=replace(b8,previous=replace(b7,previous=replace(b5,previous=altered4)))
            result=predict(dict(dataset=market[key],sha256=m['sha']),altered8);assert (result['bar'],result['direction'])==(a['bar'],a['direction'])
            if check:assert (result['grades'],result['research_horizon'])==(old['grades'],old['group']);sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,lk_AB15_input_calls=result['lk_AB15_input_calls']);print('full inference',m['n'],a['old'],'->',[a['bar'],a['direction']],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);cells=read(study/'full-visits-cells.json');scores=score(meta,cells,base,pred);ledger=[];short_rows=[];clockstats=defaultdict(Counter)
    for m in meta:
        key=str(m['n']);a=pred[key];b=base[key];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs)
        oldclock=(b['bar'],b['direction']);newclock=(a['bar'],a['direction']);oldaligned=all(oldclock==(c['at'],c['side']) for c in cs);newaligned=all(newclock==(c['at'],c['side']) for c in cs)
        for scope in ('all',m['split']):clockstats[scope].update(cases=1,old_all_clocks=oldaligned,new_all_clocks=newaligned,gain=newaligned and not oldaligned,loss=oldaligned and not newaligned,changed=newclock!=oldclock)
        if (b['bar'],b['direction'],b['grades'],b['group'])!=(a['bar'],a['direction'],a['grades'],a['group']):ledger.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],reference_group=m['group']))
        if any(c['side']=='short' for c in cs):short_rows.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],reference_clocks=[list(c) for c in sorted({(c['at'],c['side']) for c in cs})],old_clock=list(oldclock),new_clock=list(newclock),old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits']))
    scores['changes']=ledger;assert len(short_rows)==5;assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(dest/'automatic_score.json',scores);save(dest/'short_reference_score.json',dict(rows=short_rows,scope='All5 frozen short references; learned direction prior is not a short-trading rule'));save(dest/'clock_score.json',dict(stats=clockstats));print('automatic',dict(scores['stats']),flush=True);print('clock',dict(clockstats),flush=True);print('short',short_rows,flush=True);verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
