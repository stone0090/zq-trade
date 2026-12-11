"""Single learner-family change after exact five-profile14-feature controls."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestClassifier
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v4 import load
from .lk_saved_candidate import load as load_saved,bound_measure,pick,FIELDS
from .lk_posthead import enrich,EXTRA
from .lk_shallow_runtime import predict
from .pt_context_alignment_benchmark import verify_lr


def run(study,source,out):
    dest=out/'LK固定14事实浅层分级';spec=read(dest/'spec.json')
    for path,sha in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');ctl=read(out/'active_research_control.json');assert ctl['scores']==[50,315,128]
    names=sorted({r['profile'] for r in profiles.values()});bundles={n:load(study,n) for n in names};kernel=load_saved(study,names[0])[1]
    old={n:joblib.load(out/f'LK局部加头后分布/{n}.joblib') for n in names};samples=[]
    for r in read(study/'V5/连续性核验/开发父窗监督.json'):
        c=next((c for c in cells if c['dim']=='lk' and (c['n'],c['at'],c['side'],c['input_sha'])==(r['n'],r['at'],r['side'],r['sha'])),None)
        if c:
            n=r['n'];assert by[n]['split']=='development';ctx=Context.freeze(market[str(n)],r['at'],r['side'],[r['start'],r['end']]);assert digest(ctx.dataset)==r['sha']
            obs=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],ctx.side);samples.append(dict(n=n,y=c['reference'],input_sha=r['sha'],parent=list(ctx.parent),observation=obs))
    assert len(samples)==81
    heads={};fits={};designs={}
    for name in names:
        allowed=set(old[name]['train_clusters']);assert allowed==set(bundles[name].original[0]['train_clusters']);assert old[name]['spec_sha']==digest(read(out/'LK局部加头后分布/spec.json'))
        rows=[r for r in samples if r['observation'] and r['y'] in ('A','B') and by[r['n']]['cluster'] in allowed]
        for r in rows:assert tuple(r['observation']['facts'])==(*FIELDS,*EXTRA)
        X=[list(r['observation']['facts'].values()) for r in rows];y=[r['y'] for r in rows];original=old[name]['model'];verify_lr(original,clone(original).fit(X,y));assert original[1].class_weight is None
        path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec) and saved['train_clusters']==sorted(allowed);head=saved['model']
        else:
            head=make_pipeline(clone(original[0]),RandomForestClassifier(**spec['forest_parameters'])).fit(X,y)
            joblib.dump(dict(model=head,train_clusters=sorted(allowed),features=[*FIELDS,*EXTRA],spec_sha=digest(spec)),path)
        for attr in ('mean_','var_','scale_'):np.testing.assert_allclose(getattr(head[0],attr),getattr(original[0],attr),rtol=1e-12,atol=1e-12)
        heads[name]=head;designs[name]=rows;fits[name]=dict(cases=len(rows),classes=Counter(y),columns=14,original_LR_and_scaler_exact=True,new_scaler_exact=True,train_clusters=sorted(allowed))
        print('fit',name,{k:v for k,v in fits[name].items() if k!='train_clusters'},flush=True)
    save(dest/'training_designs.json',designs);save(dest/'fit_verification.json',fits)
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==ctl['variant'];base=read(Path(ctl['predictions']));previous=read(out/'LK局部加头后分布/automatic_predictions.json')
    observed={}
    def get(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in observed:
            p=points['records'][key];ctx=Context.freeze(market[str(n)],at,side,p['parent']);assert digest(ctx.dataset)==p['input_sha']
            observed[key]=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],side)
        return observed[key]
    stats=defaultdict(Counter);rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in fits[name]['train_clusters'];p=points['records'][f"{n}/{c['at']}_{c['side']}"];obs=get(n,c['at'],c['side']);raw=p['raw_heads']['lk'];prior=pick(old[name]['model'],obs,raw);new=pick(heads[name],obs,raw)
        for scope in ('all',by[n]['split']):stats[scope].update(cases=1,raw_correct=raw==c['reference'],prior14_correct=prior==c['reference'],new_correct=new==c['reference'],gain=new==c['reference']!=prior,loss=prior==c['reference']!=new)
        rows.append(dict(n=n,raw=raw,prior14=prior,new=new,reference=c['reference']))
    save(dest/'given_lk_score.json',dict(stats=stats,rows=rows));print('given',dict(stats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};traces={};sentinel=any(a.get('unchanged_sentinel') for a in pred.values())
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        name=profiles[key]['profile'];b=base[key];p=points['records'][f"{n}/{b['bar']}_{b['direction']}"];obs=get(n,b['bar'],b['direction']);hook=p['initial_assembly']['lk'];new=pick(heads[name],obs,hook);prior=pick(old[name]['model'],obs,hook);changed=new!=hook
        reuse='accepted' if not changed else ('frozen14_LR_actual_full' if new==prior and previous[key]['replayed'] else None)
        check=reuse=='accepted' and not sentinel
        if reuse and not check:pred[key]={**(b if reuse=='accepted' else previous[key]),'replayed':False,'reused_from':reuse}
        else:
            r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name],heads[name],kernel)
            assert (r['bar'],r['direction'])==(b['bar'],b['direction'])
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_input_calls=r['lk_input_calls'],unchanged_sentinel=check)
            print('full inference',n,'hook',hook,'->',new,flush=True)
        traces[key]=dict(input_sha=p['input_sha'],parent=p['parent'],original_hook=hook,old14_hook=prior,new_hook=new,reuse_basis=reuse,observation=obs);save(path,pred)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',traces)
    totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];v=previous[key];x=score_case(b,cs);y=score_case(a,cs);z=score_case(v,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],prior14_exact=z['exact'],prior14_flat=z['correct'],prior14_group=v['group']==m['group'],vs_prior_gain=y['exact'] and not z['exact'],vs_prior_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
    save(dest/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
