"""One new motion-composition fact on the frozen full-reference LK cohort."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v5 import load,VERSION
from .lk_gap_transport import append,FIELD
from .lk_saved_candidate import pick
from .lk_gap_runtime import predict


def run(study,source,out):
    dest=out/'LK后段缺口移动占比';spec=read(dest/'spec.json')
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[51,312,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');bundles={n:load(study,n) for n in sorted({v['profile'] for v in profiles.values()})}
    old_design=read(out/'LK固定14事实浅层分级/training_designs.json');control=read(out/'LK训练父窗来源内层对齐/control_reproduction.json');heads={};design={};fits={}
    for name,b in bundles.items():
        assert control[name]['forest_trees_exact']==128 and control[name]['rows']==len(old_design[name]);rows=[]
        for r in old_design[name]:
            n=r['n'];assert by[n]['split']=='development' and by[n]['cluster'] in b.previous.original[0]['train_clusters'];bars=market[str(n)]['bars'];obs=r['observation'];extended=append(obs,bars)
            np.testing.assert_array_equal(list(extended['facts'].values())[:14],list(obs['facts'].values()));assert extended['gap_transport']['span'][1]==obs['span'][1]
            rows.append({**r,'observation':extended})
        X=[list(r['observation']['facts'].values()) for r in rows];y=[r['y'] for r in rows];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(b.lk_model).fit(X,y);joblib.dump(dict(model=head,train_clusters=sorted(b.previous.original[0]['train_clusters']),spec_sha=digest(spec),features=[*rows[0]['observation']['facts']]),path)
        for old_stage,new_stage in zip(b.lk_model,head):assert old_stage.get_params(deep=False)==new_stage.get_params(deep=False)
        for field in ('mean_','var_','scale_'):np.testing.assert_allclose(getattr(head[0],field)[:14],getattr(b.lk_model[0],field),rtol=1e-12,atol=1e-12)
        heads[name]=head;design[name]=rows;fits[name]=dict(cases=len(rows),classes=Counter(y),old_columns=14,new_columns=15,original14_vectors_exact=True,parameters_unchanged=True,old_scaler14_reproduced=True,old128_tree_reproduction_reused=True,undefined_motion_fractions=sum(not r['observation']['gap_transport']['fraction_defined'] for r in rows));print('fit',name,fits[name],flush=True)
    save(dest/'training_designs.json',design);save(dest/'fit_verification.json',fits)
    points=read(Path(ctl['context_receipts']));base=read(Path(ctl['predictions']));v4=read(Path(read(out/'research_control_pt_candidate_witness_v4.json')['predictions']));alignment=read(out/'LK训练父窗来源内层对齐/common_market/automatic_predictions.json');alignment_hooks=read(out/'LK训练父窗来源内层对齐/common_market/decision_trace.json');cells=read(study/'full-visits-cells.json');measured={}
    def observation(n,at,side):
        key=f'{n}/{at}_{side}'
        if key not in measured:
            p=points['records'][key];ctx=Context.freeze(market[str(n)],at,side);assert digest(ctx.dataset)==p['input_sha'];measured[key]=append(p['lk_candidate'].get('observation'),ctx.dataset['bars'])
        return measured[key]
    given=defaultdict(Counter);given_rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in bundles[name].previous.original[0]['train_clusters'];p=points['records'][f"{n}/{c['at']}_{c['side']}"];raw=p['raw_heads']['lk'];old=pick(bundles[name].lk_model,p['lk_candidate'].get('observation'),raw);new=pick(heads[name],observation(n,c['at'],c['side']),raw)
        for scope in ('all',by[n]['split']):given[scope].update(cases=1,old_correct=old==c['reference'],new_correct=new==c['reference'],gain=new==c['reference']!=old,loss=old==c['reference']!=new)
        given_rows.append(dict(n=n,old=old,new=new,reference=c['reference']))
    save(dest/'given_lk_score.json',dict(stats=given,rows=given_rows,scope='Standalone A/B proposal with historical C/S backoff; not an assembled automatic score'));print('given',dict(given),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};traces=read(dest/'decision_trace.json') if (dest/'decision_trace.json').exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];name=profiles[key]['profile'];p=points['records'][f"{n}/{b['bar']}_{b['direction']}"];obs=observation(n,b['bar'],b['direction']);original=p['lk_candidate']['old_assembly_hook'];primary=p['lk_candidate']['new_assembly_hook'];new=pick(heads[name],obs,original);sources={}
        if new==primary:sources['primary51']=base
        if new==original:sources['recipe4']=v4
        if new==alignment_hooks[key]['new_hook']:sources['frozen_market_parent_arm']=alignment
        reuse=next(iter(sources),None);check=bool(reuse) and not sentinel
        if reuse and not check:pred[key]={**sources[reuse][key],'replayed':False,'reused_from':reuse}
        else:
            r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name].previous,heads[name],bundles[name].lk_kernel);assert (r['bar'],r['direction'])==(b['bar'],b['direction']);assert r['lk_input_calls'][0]['gap_transport']==(obs['gap_transport'] if obs else None)
            if check:
                known=sources[reuse][key];assert (r['grades'],r['research_horizon'])==(known['grades'],known['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_input_calls=r['lk_input_calls'],unchanged_sentinel=check);print('full inference',n,'hook',original,primary,'->',new,flush=True)
        traces[key]=dict(input_sha=p['input_sha'],original_hook=original,primary_hook=primary,new_hook=new,observation=obs,reused_from=reuse);save(path,pred);save(dest/'decision_trace.json',traces)
    save(dest/'automatic_predictions.json',pred);totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(dest/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
