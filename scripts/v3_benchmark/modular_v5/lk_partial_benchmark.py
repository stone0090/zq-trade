"""Single factor: retain partial LK observations rather than discard them."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v4 import load,predict
from .lk_saved_candidate import load as load_saved,bound_measure,pick
from .lk_posthead import enrich
from .lk_partial import partial,legacy_cutoff,candidate_scope,FEATURES


def run(study,source,out):
    dest=out/'LK部分观测保留';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    lk={(c['n'],c['at'],c['side']):c for c in cells if c['dim']=='lk'};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    names=sorted({r['profile'] for r in profiles.values()});models={n:load(study,n) for n in names}
    frozen={n:joblib.load(out/f'LK局部加头后分布/{n}.joblib') for n in names};_,kernel=load_saved(study,names[0]);samples=[]
    for r in read(study/'V5/连续性核验/开发父窗监督.json'):
        c=lk.get((r['n'],r['at'],r['side']))
        if not c or c['input_sha']!=r['sha']:continue
        ctx=Context.freeze(market[str(r['n'])],r['at'],r['side'],[r['start'],r['end']])
        old=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side);new=partial(legacy_cutoff(ctx))
        if old:
            assert new['facts']['local_pullback_present']==1.
            np.testing.assert_allclose(list(old['facts'].values()),list(new['facts'].values())[:-1],rtol=1e-12,atol=1e-12)
        samples.append(dict(n=r['n'],old=old,new=new,y=c['reference']))
    assert len(samples)==81
    heads={};fits={};designs={}
    for name in names:
        assert frozen[name]['spec_sha']==digest(read(out/'LK局部加头后分布/spec.json'))
        allowed=set(frozen[name]['train_clusters']);assert allowed==set(models[name].original[0]['train_clusters'])
        train=[r for r in samples if r['old'] and r['y'] in ('A','B') and by[r['n']]['cluster'] in allowed]
        original=frozen[name]['model'];replica=clone(original).fit([list(r['old']['facts'].values()) for r in train],[r['y'] for r in train])
        for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
            for field in fields:
                if field=='classes_':np.testing.assert_array_equal(getattr(original[i],field),getattr(replica[i],field))
                else:np.testing.assert_allclose(getattr(original[i],field),getattr(replica[i],field),rtol=1e-12,atol=1e-12)
        extended=[r for r in samples if r['new'] and r['y'] in ('A','B') and by[r['n']]['cluster'] in allowed]
        X=[list(r['new']['facts'].values()) for r in extended];y=[r['y'] for r in extended]
        head=clone(original).fit(X,y);heads[name]=head
        fits[name]=dict(frozen14_reproduced=True,old_train_cases=len(train),new_train_cases=len(extended),classes=Counter(y),partial_rows=sum(r['new']['facts']['local_pullback_present']==0. for r in extended),columns=15)
        designs[name]=[dict(n=r['n'],y=r['y'],observation=r['new']) for r in extended]
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),features=list(FEATURES),spec_sha=digest(spec)),dest/f'{name}.joblib')
        print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant'];base=read(Path(control['predictions']));raw_stats=defaultdict(Counter);raw_rows=[]
    def observed(n,at,side):
        point=points['records'][f'{n}/{at}_{side}'];ctx=Context.freeze(market[str(n)],at,side,point['parent'])
        return partial(legacy_cutoff(ctx))
    for c in lk.values():
        n=c['n'];name=profiles[str(n)]['profile'];point=points['records'][f"{n}/{c['at']}_{c['side']}"];assert point['input_sha']==c['input_sha']
        ctx=Context.freeze(market[str(n)],c['at'],c['side'],point['parent']);old=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side);obs=observed(n,c['at'],c['side']);raw=point['raw_heads']['lk']
        prior=pick(frozen[name]['model'],old,raw);new=pick(heads[name],obs,raw)
        for scope in ('all',by[n]['split']):raw_stats[scope].update(total=1,old_correct=prior==c['reference'],new_correct=new==c['reference'],gain=new==c['reference']!=prior,loss=prior==c['reference']!=new,partial=bool(obs and not obs['facts']['local_pullback_present']))
        raw_rows.append(dict(n=n,old=prior,new=new,reference=c['reference'],observation=obs))
    save(dest/'given_lk_score.json',dict(stats=raw_stats,rows=raw_rows));print('raw',dict(raw_stats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred);trace={}
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];assert m['cluster'] not in frozen[name]['train_clusters']
        obs=observed(n,b['bar'],b['direction']);proposed=pick(heads[name],obs,b['grades']['lk']);changed=proposed!=b['grades']['lk'];check=not changed and not sentinel
        if changed or check:
            with candidate_scope(heads[name]):r=predict(dict(dataset=market[key],sha256=m['sha']),models[name])
            assert (r['bar'],r['direction'],r['grades']['lk'])==(b['bar'],b['direction'],proposed)
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        trace[key]=dict(old=b['grades']['lk'],new=proposed,observation=obs,changed=changed);save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    previous=read(out/'LK局部加头后分布/automatic_predictions.json');stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];p=previous[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(p,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],frozen14_exact=z['exact'],frozen14_flat=z['correct'],frozen14_group=p['group']==m['group'],vs14_gain=y['exact'] and not z['exact'],vs14_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],frozen14_exact=z['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
