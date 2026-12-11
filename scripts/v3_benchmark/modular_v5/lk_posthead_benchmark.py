"""Append8 post-head facts to exactly reproduced saved6-fact LK classifiers."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import joblib
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v4 import load,predict
from .lk_saved_candidate import load as load_saved,bound_measure,pick,FIELDS
from .lk_posthead import enrich,candidate_scope,EXTRA


def run(study,source,out):
    dest=out/'LK局部加头后分布';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');lk={(c['n'],c['at'],c['side']):c for c in cells if c['dim']=='lk'}
    refs=read(study/'V5/连续性核验/开发父窗监督.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    names=sorted({r['profile'] for r in profiles.values()});models={n:load(study,n) for n in names};saved={n:load_saved(study,n) for n in names};kernel=saved[names[0]][1]
    samples=[]
    for r in refs:
        c=lk.get((r['n'],r['at'],r['side']))
        if not c or c['input_sha']!=r['sha']:continue
        n=r['n'];assert by[n]['split']=='development';ctx=Context.freeze(market[str(n)],r['at'],r['side'],[r['start'],r['end']])
        old=bound_measure(ctx,kernel);new=enrich(old,ctx.dataset['bars'],ctx.side);samples.append((n,old,new,c['reference']))
    assert len(samples)==81
    heads={};fits={}
    for name in names:
        frozen=saved[name][0];allowed=set(frozen['train_clusters']);assert allowed==set(models[name].original[0]['train_clusters'])
        train=[r for r in samples if r[1] and r[3] in ('A','B') and by[r[0]]['cluster'] in allowed]
        X=[list(r[1]['facts'].values()) for r in train];y=[r[3] for r in train];original=frozen['model'];replica=clone(original).fit(X,y)
        for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
            for field in fields:
                if field=='classes_':np.testing.assert_array_equal(getattr(original[i],field),getattr(replica[i],field))
                else:np.testing.assert_allclose(getattr(original[i],field),getattr(replica[i],field),rtol=1e-12,atol=1e-12)
        Z=[list(r[2]['facts'].values()) for r in train];head=clone(original).fit(Z,y);heads[name]=head
        fits[name]=dict(exact_original_design_reproduced=True,cases=len(train),classes=Counter(y),old_columns=6,new_columns=14)
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),features=[*FIELDS,*EXTRA],spec_sha=digest(spec)),dest/f'{name}.joblib')
    save(dest/'fit_verification.json',fits);print('fits',fits,flush=True)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant'];base=read(Path(control['predictions']));raw_stats=defaultdict(Counter);raw_rows=[]
    for c in lk.values():
        n=c['n'];name=profiles[str(n)]['profile'];point=points['records'][f"{n}/{c['at']}_{c['side']}"];assert point['input_sha']==c['input_sha']
        ctx=Context.freeze(market[str(n)],c['at'],c['side'],point['parent']);old=bound_measure(ctx,kernel);new=enrich(old,ctx.dataset['bars'],ctx.side)
        raw=point['raw_heads']['lk'];prior=pick(saved[name][0]['model'],old,raw);proposed=pick(heads[name],new,raw)
        for scope in ('all',by[n]['split']):raw_stats[scope].update(total=1,original_raw_correct=raw==c['reference'],six_fact_correct=prior==c['reference'],new_correct=proposed==c['reference'],gain=proposed==c['reference']!=prior,loss=prior==c['reference']!=proposed)
        raw_rows.append(dict(n=n,old=prior,new=proposed,reference=c['reference']))
    save(dest/'given_lk_score.json',dict(stats=raw_stats,rows=raw_rows));print('raw',dict(raw_stats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};trace={};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];model=models[name];head=heads[name]
        assert m['cluster'] not in saved[name][0]['train_clusters']
        point=points['records'][f"{n}/{b['bar']}_{b['direction']}"];ctx=Context.freeze(market[key],b['bar'],b['direction'],point['parent'])
        obs=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side);proposed=pick(head,obs,b['grades']['lk']);changed=proposed!=b['grades']['lk'];check=not changed and not sentinel
        if changed or check:
            with candidate_scope(head,kernel):r=predict(dict(dataset=market[key],sha256=m['sha']),model)
            assert (r['bar'],r['direction'],r['grades']['lk'])==(b['bar'],b['direction'],proposed)
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        trace[key]=dict(old=b['grades']['lk'],new=proposed,observation=obs,changed=changed);save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    six=read(out/'LK旧候选当前上下文/automatic_predictions.json');stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];p=six[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(p,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],six_fact_exact=z['exact'],six_fact_flat=z['correct'],six_fact_group=p['group']==m['group'],vs_six_gain=y['exact'] and not z['exact'],vs_six_loss=z['exact'] and not y['exact'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
