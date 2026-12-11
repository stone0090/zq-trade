"""Same-cohort training pool alignment, crossing frozen old/new inference pools."""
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
from .research_runtime_v10 import load,predict as old_pool_predict,VERSION
from .clock_band_center_candidates import predict as new_pool_predict
from .clock_measured_gate import choose
from .clock_parent_span_benchmark import verify_sources
from .clock_reaction_price_tie import FEATURE
from .lk_ab_market_retention import score


def durable(matrix):return [[None if not np.isfinite(v) else float(v) for v in row] for row in matrix]


def run(study,source,out):
    dest=out/'时点中心候选训练输入对齐2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));design=read(out/'入口连续外收单特征/training_designs.json');verified=read(out/'入口几何反应价距离_单位化并列/training_designs.json');data={}
    for m in meta:
        key=str(m['n']);raw=read(out/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json");old=read(out/'入口几何反应价距离_单位化并列/market_facts'/f"{m['n']:03}.json");new=read(out/'时点价带中心交集候选/market_facts'/f"{m['n']:03}.json");assert raw['coords']==old['coords']==new['coords'];X=np.asarray(raw['original16']);matrices={}
        for mode,r in [('old',old),('new',new)]:matrices[mode]=np.column_stack((X,np.asarray([np.nan if o['facts']['value'] is None else o['facts']['value'] for o in r['observations']],dtype=float)))
        data[key]=(raw['coords'],X,matrices)
    bundles={name:load(study,name) for name in design};altered={};fits={};training={}
    for name,rows in design.items():
        b=bundles[name];base4=b.previous.previous.previous.previous.previous;allowed=set(base4.original[0]['train_clusters']);oldx=[];newx=[];y=[];weights=[]
        for row in rows:
            n=row['n'];assert by[n]['split']=='development' and by[n]['cluster']==row['source'] and row['source'] in allowed;coords,X,Z=data[str(n)];assert coords==row['coords'];oldx.extend(Z['old']);newx.extend(Z['new']);y.extend(row['targets']);weights.extend(row['weights'])
        prior=verified[name];assert prior['original_training_order']==[r['n'] for r in rows]
        assert (prior['old16_sha'],prior['targets_sha'],prior['sample_weights_sha'],prior['new17_sha'])==(digest(np.asarray(oldx)[:,:16].tolist()),digest(y),digest(weights),digest(durable(oldx)))
        np.testing.assert_array_equal(np.asarray(newx)[:,:16],np.asarray(oldx)[:,:16]);path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(b.clock_head).fit(newx,y,sample_weight=weights);joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),extra_feature=FEATURE,missing='native_nan',training_pool='midpoint_unrepresented_triples'),path)
        assert head.get_params()==b.clock_head.get_params();altered[name]=replace(b,clock_head=head);a=np.asarray(oldx)[:,-1];z=np.asarray(newx)[:,-1];changed=~np.isclose(a,z,rtol=1e-12,atol=1e-12,equal_nan=True)
        training[name]={**prior,'old_augmented17_sha_verified':True,'new_training17_sha':digest(durable(newx)),'original_rows':len(rows),'fixed_y_weights_order':True};fits[name]=dict(cases=len(rows),rows=len(y),changed_rows=int(changed.sum()),old_observed=int(np.isfinite(a).sum()),new_observed=int(np.isfinite(z).sum()),old_positive_observed=sum(bool(t and np.isfinite(v)) for t,v in zip(y,a)),new_positive_observed=sum(bool(t and np.isfinite(v)) for t,v in zip(y,z)),train_clusters=sorted(allowed),parameters_unchanged=True);print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',training);known=[('primary_recipe10',base),('old_train_new_pool',read(out/'时点价带中心交集候选/automatic_predictions.json')),('recipe9_control',read(Path(read(out/'preserved_controls/recipe9_before_phase39.json')['predictions']))),('completed_ungated_clock',read(out/'入口几何反应价距离_单位化并列/automatic_predictions.json'))];summary={}
    for mode in ['old','new']:
        folder=dest/('new_train_'+mode+'_pool');clocks={}
        for m in meta:
            key=str(m['n']);name=profiles[key]['profile'];b=altered[name];assert m['cluster'] not in fits[name]['train_clusters'];coords,X,Z=data[key];base4=b.previous.previous.previous.previous.previous;oldp=base4.original[0]['locator'].predict_proba(X);newp=b.clock_head.predict_proba(Z[mode]);g=choose(oldp,newp,Z[mode][:,-1]);clocks[key]={**g,'legacy_clock':coords[g['legacy_index']][:2],'proposed_clock':coords[g['proposed_index']][:2],'selected_clock':coords[g['index']][:2],'baseline_clock':[base[key]['bar'],base[key]['direction']]}
        save(folder/'market_clocks.json',clocks)
        # Source-disjoint model clocks are sealed before any score is computed.
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            g=clocks[key];clock=g['selected_clock'];same=next(((n,p[key]) for n,p in known if [p[key]['bar'],p[key]['direction']]==clock),None);check=same is not None and not sentinel
            if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                fn=old_pool_predict if mode=='old' else new_pool_predict;result=fn(dict(dataset=market[key],sha256=m['sha']),altered[profiles[key]['profile']]);assert [result['bar'],result['direction']]==clock
                if check:assert (result['grades'],result['research_horizon'])==(same[1]['grades'],same[1]['group']);sentinel=True
                r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],pt_review=result['pt_review'],replayed=True,unchanged_sentinel=check);print('full',mode,m['n'],g['baseline_clock'],'->',clock,flush=True)
            pred[key]={**r,'clock_evidence_gate':{k:v for k,v in g.items() if k!='baseline_clock'}};save(path,pred)
        save(folder/'automatic_predictions.json',pred);cells=read(study/'full-visits-cells.json');scores=score(meta,cells,base,pred);ledger=[];clockstats=defaultdict(Counter)
        for m in meta:
            key=str(m['n']);b=base[key];a=pred[key];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs);oldclock=[b['bar'],b['direction']];newclock=[a['bar'],a['direction']];changed=oldclock!=newclock;xo=all(oldclock==[c['at'],c['side']] for c in cs);yn=all(newclock==[c['at'],c['side']] for c in cs)
            for scope in ['all',m['split']]:clockstats[scope].update(cases=1,old_all_clocks=xo,new_all_clocks=yn,gain=yn and not xo,loss=xo and not yn,changed=changed)
            if changed or b['grades']!=a['grades'] or b['group']!=a['group']:ledger.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits']))
        scores['changes']=ledger;save(folder/'automatic_score.json',scores);save(folder/'clock_score.json',dict(stats=clockstats));summary[mode]=scores['stats'];known.append(('new_train_'+mode+'_pool',pred));print('automatic',mode,scores['stats'],flush=True)
    save(dest/'summary.json',dict(new_training=summary,completed_controls=dict(old_train_old_pool=[57,323,135],old_train_new_pool=[57,317,135]),scope='Same-cohort2x2. Only the17th training input changes; no validation labels fit. All70 original files and grade assembly preserved.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['study','source','out']:p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
