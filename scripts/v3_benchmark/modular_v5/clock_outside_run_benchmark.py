"""Append one clock-role fact to the exact original HGB training design."""
import argparse
from pathlib import Path
from dataclasses import replace
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime_v4 import load,predict
from .locator_relative import MarketClock
from .clock_outside_run import enrich
from v3_event_locator import proposals


def run(study,source,out):
    dest=out/'入口连续外收单特征';spec=read(dest/'spec.json')
    for path,sha in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    refs={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));assert ctl['scores']==[50,315,128]
    bundles={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})};data={}
    for m in meta:
        key=str(m['n']);assert digest(market[key])==m['sha'];coords,X=proposals(market[key]);data[key]=(coords,X,enrich(market[key],coords,X))
    heads={};fits={};designs={}
    for name,b in bundles.items():
        allowed=set(b.original[0]['train_clusters']);xx=[];extra=[];yy=[];ww=[];rows=[]
        for n,r in refs.items():
            if r['cluster'] not in allowed:continue
            assert by[n]['split']=='development'
            coords,X,Z=data[str(n)];target=np.asarray([c[:2]==(r['endpoint'],r['side']) for c in coords])
            if not target.any():continue
            weight=np.where(target,1.,1/max(1,sum(~target)));xx.extend(X);extra.extend(Z);yy.extend(target);ww.extend(weight)
            rows.append(dict(n=n,source=r['cluster'],input_sha=by[n]['sha'],coords=[list(c) for c in coords],targets=target.tolist(),prior_outside_run=Z[:,-1].tolist(),weights=weight.tolist()))
        old=b.original[0]['locator'];replica=clone(old).fit(xx,yy,sample_weight=ww)
        assert len(replica._predictors)==len(old._predictors)
        for original,rebuilt in zip(old._predictors,replica._predictors):
            assert len(original)==len(rebuilt)
            for a,z in zip(original,rebuilt):np.testing.assert_array_equal(a.nodes,z.nodes)
        np.testing.assert_allclose(old.predict_proba(xx),replica.predict_proba(xx),rtol=1e-12,atol=1e-12)
        head=clone(old).fit(extra,yy,sample_weight=ww);assert head.get_params()==old.get_params();heads[name]=head;designs[name]=rows
        fits[name]=dict(cases=len(rows),rows=len(yy),old_columns=16,new_columns=17,original65_tree_nodes_exact=True,original_probabilities_exact=True,parameters_unchanged=True,train_clusters=sorted(allowed))
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),feature='prior_consecutive_outside_closes'),dest/f'{name}.joblib');print('fit',name,{k:v for k,v in fits[name].items() if k!='train_clusters'},flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs)
    choices={}
    for m in meta:
        key=str(m['n']);name=profiles[key]['profile'];assert m['cluster'] not in fits[name]['train_clusters'];coords,X,Z=data[key];prob=heads[name].predict_proba(Z);i=int(prob[:,1].argmax());j=int(bundles[name].original[0]['locator'].predict_proba(X)[:,1].argmax());assert coords[j][:2]==(base[key]['bar'],base[key]['direction'])
        choices[key]=dict(bar=coords[i][0],direction=coords[i][1],old=list(coords[j][:2]),prior_outside_run=float(Z[i,-1]),old_prior_outside_run=float(Z[j,-1]),profile=name)
    save(dest/'market_clocks.json',choices);print('clocks sealed',sum((a['bar'],a['direction'])!=tuple(a['old']) for a in choices.values()),flush=True)
    previous=read(out/'首次启动时点角色2x2/old_pt/automatic_predictions.json');path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(a.get('unchanged_sentinel') for a in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        a=choices[key];b=base[key];same=(a['bar'],a['direction'])==(b['bar'],b['direction']);known=previous[key];same_known=(a['bar'],a['direction'])==(known['bar'],known['direction'])
        if same and sentinel:pred[key]={**b,'replayed':False,'reused_from':'accepted'}
        elif same_known and not same:pred[key]={**known,'replayed':False,'reused_from':'frozen_role_old_pt_same_clock'}
        else:
            name=a['profile'];coords,X,Z=data[key];bnd=bundles[name];prob=heads[name].predict_proba(Z);wrapped=replace(bnd,original=({**bnd.original[0],'locator':MarketClock(X,prob)},*bnd.original[1:]));r=predict(dict(dataset=market[key],sha256=m['sha']),wrapped)
            assert (r['bar'],r['direction'])==(a['bar'],a['direction']);pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
            if same:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);pred[key]['unchanged_sentinel']=True;sentinel=True
            print('full inference',m['n'],a['old'],'->',[a['bar'],a['direction']],flush=True)
        save(path,pred)
    save(dest/'automatic_predictions.json',pred)
    cells=read(study/'full-visits-cells.json');stats=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        key=str(m['n']);cs=[c for c in cells if c['n']==m['n']];b=base[key];a=pred[key];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['bar'],b['direction'],b['grades'],b['group'])!=(a['bar'],a['direction'],a['grades'],a['group']):changes.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
    save(dest/'automatic_score.json',dict(stats=stats,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
