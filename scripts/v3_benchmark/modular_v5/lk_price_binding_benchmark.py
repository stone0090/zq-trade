"""Single-factor21 vs frozen14 LK facts, source-nested market PT selections."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v4 import load,predict
from .lk_saved_candidate import load as load_saved,bound_measure,pick,FIELDS as LOCAL
from .lk_posthead import enrich,EXTRA
from .lk_price_binding import selected_band,bind,choose,candidate_scope,FIELDS
from v5_bound_excursion_replay import prepare


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def run(study,source,out):
    dest=out/'LK主体与选中PT价带';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    lk={(c['n'],c['at'],c['side']):c for c in cells if c['dim']=='lk'}
    refs=read(study/'V5/连续性核验/开发父窗监督.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    names=sorted({r['profile'] for r in profiles.values()});models={n:load(study,n) for n in names};saved={n:load_saved(study,n) for n in names};kernel=saved[names[0]][1]
    frozen={n:joblib.load(out/f'LK局部加头后分布/{n}.joblib') for n in names}
    for name in names:assert frozen[name]['spec_sha']==digest(read(out/'LK局部加头后分布/spec.json'))
    # Reproduce the exact historical inner-selector cache identity. The key set
    # covers market contexts, not targets; fit groups exclude outer and own source.
    previous=read(study/'V5/连续性核验/释放可评与止步/前置断层同窗回放.json')['rows']
    cache_keys=sorted(f"{r['n']}/{k}" for r in previous for k in r['values'] if prepare(market[str(r['n'])],k,wick=True))
    references=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    samples=[]
    for r in refs:
        c=lk.get((r['n'],r['at'],r['side']))
        if not c or c['input_sha']!=r['sha']:continue
        n=r['n'];assert by[n]['split']=='development'
        ctx=Context.freeze(market[str(n)],r['at'],r['side'],[r['start'],r['end']])
        obs=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side)
        samples.append(dict(n=n,context=ctx,old=obs,y=c['reference']))
    assert len(samples)==81
    heads={};fits={};designs={};selector_receipts={}
    for name in names:
        allowed=set(frozen[name]['train_clusters']);assert allowed==set(models[name].original[0]['train_clusters'])
        train=[r for r in samples if r['old'] and r['y'] in ('A','B') and by[r['n']]['cluster'] in allowed]
        X=[list(r['old']['facts'].values()) for r in train];y=[r['y'] for r in train]
        original=frozen[name]['model'];replica=clone(original).fit(X,y)
        for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
            for field in fields:
                if field=='classes_':np.testing.assert_array_equal(getattr(original[i],field),getattr(replica[i],field))
                else:np.testing.assert_allclose(getattr(original[i],field),getattr(replica[i],field),rtol=1e-12,atol=1e-12)
        ranks={};design=[]
        for r in train:
            blocked=by[r['n']]['cluster'];assert blocked in allowed
            if blocked not in ranks:
                path=out/'PT评级去直接启动特征'/f'inner-{name}-{blocked[:16]}.joblib'
                rank=joblib.load(path)
                expected=digest(dict(groups=sorted(allowed-{blocked}),examples=references,cache_keys=cache_keys,blocked=blocked))
                assert rank['identity']==expected,'Inner selector scope does not match outer/own-source exclusion'
                ranks[blocked]=rank['model'];selector_receipts[str(path)]=dict(sha256=sha(path),identity=expected,outer=name,blocked=blocked,train_clusters=sorted(allowed-{blocked}))
            ctx=r['context'];price=selected_band(ctx.dataset,ctx.at,ctx.side,ctx.parent,ranks[blocked])
            assert price is not None,'Frozen factor requires all training rows to have a PT hypothesis'
            obs=bind(r['old'],ctx.dataset['bars'],ctx.side,price)
            assert tuple(obs['facts'])==(*LOCAL,*EXTRA,*FIELDS)
            design.append(dict(n=r['n'],y=r['y'],observation=obs,pt=price,blocked=blocked))
        head=clone(original).fit([list(r['observation']['facts'].values()) for r in design],y);heads[name]=head
        fits[name]=dict(frozen14_reproduced=True,cases=len(train),classes=Counter(y),old_columns=14,new_columns=21,nested_pt_sources=len(ranks))
        designs[name]=design
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),features=[*LOCAL,*EXTRA,*FIELDS],spec_sha=digest(spec)),dest/f'{name}.joblib')
        print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs);save(dest/'nested_selector_receipts.json',selector_receipts)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant'];base=read(Path(control['predictions']))
    raw_stats=defaultdict(Counter);raw_rows=[]
    def observation(n,at,side):
        name=profiles[str(n)]['profile'];point=points['records'][f'{n}/{at}_{side}']
        ctx=Context.freeze(market[str(n)],at,side,point['parent']);old=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side)
        price=selected_band(ctx.dataset,at,side,ctx.parent,models[name].pt['selector']) if old else None
        return old,bind(old,ctx.dataset['bars'],ctx.side,price)
    for c in lk.values():
        n=c['n'];name=profiles[str(n)]['profile'];point=points['records'][f"{n}/{c['at']}_{c['side']}"]
        assert point['input_sha']==c['input_sha'];old,obs=observation(n,c['at'],c['side']);raw=point['raw_heads']['lk']
        prior=pick(frozen[name]['model'],old,raw);proposed=choose(heads[name],frozen[name]['model'],obs,raw)
        for scope in ('all',by[n]['split']):raw_stats[scope].update(total=1,original_raw_correct=raw==c['reference'],frozen14_correct=prior==c['reference'],new_correct=proposed==c['reference'],gain=proposed==c['reference']!=prior,loss=prior==c['reference']!=proposed,old_missing=old is None,price_missing=bool(obs and obs['price_status']=='missing_market_price_context'))
        raw_rows.append(dict(n=n,old=prior,new=proposed,reference=c['reference'],observation=obs))
    save(dest/'given_lk_score.json',dict(stats=raw_stats,rows=raw_rows));print('raw',dict(raw_stats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};trace={};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];old,obs=observation(n,b['bar'],b['direction'])
        proposed=choose(heads[name],frozen[name]['model'],obs,b['grades']['lk']);changed=proposed!=b['grades']['lk'];check=not changed and not sentinel
        if changed or check:
            with candidate_scope(heads[name],frozen[name]['model'],kernel,models[name].pt['selector']):
                r=predict(dict(dataset=market[key],sha256=m['sha']),models[name])
            assert (r['bar'],r['direction'],r['grades']['lk'])==(b['bar'],b['direction'],proposed)
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        trace[key]=dict(old=b['grades']['lk'],new=proposed,observation=obs,changed=changed);save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    fourteen=read(out/'LK局部加头后分布/automatic_predictions.json');stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];p=fourteen[str(n)];x=score_case(b,cs);y=score_case(a,cs);z=score_case(p,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],frozen14_exact=z['exact'],frozen14_flat=z['correct'],frozen14_group=p['group']==m['group'],vs14_gain=y['exact'] and not z['exact'],vs14_loss=z['exact'] and not y['exact'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],frozen14_exact=z['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
