"""One factor: saved LK candidate under the current market-derived context."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v4 import load,predict
from .research_runtime_v3 import context_scope
from .lk_saved_candidate import load as load_candidate,bound_measure,observe,candidate_scope,pick


def run(study,source,out):
    dest=out/'LK旧候选当前上下文';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    base=read(Path(control['predictions']));meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json')
    profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant']
    models={name:load(study,name) for name in sorted({r['profile'] for r in profiles.values()})};candidates={name:load_candidate(study,name) for name in models}
    for name,(fitted,kernel) in candidates.items():assert set(fitted['train_clusters'])==set(models[name].original[0]['train_clusters'])
    raw_stats=defaultdict(Counter);raw_rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];point=points['records'][f"{n}/{c['at']}_{c['side']}"];assert point['input_sha']==c['input_sha']
        fitted,kernel=candidates[profiles[str(n)]['profile']];obs=bound_measure(Context.freeze(market[str(n)],c['at'],c['side'],point['parent']),kernel)
        old=point['raw_heads']['lk'];new=pick(fitted['model'],obs,old)
        assembled_old=point['grades']['lk'];assembled_new=pick(fitted['model'],obs,assembled_old)
        for scope in ('all',by[n]['split']):raw_stats[scope].update(total=1,old_correct=old==c['reference'],new_correct=new==c['reference'],old_assembled=assembled_old==c['reference'],new_assembled=assembled_new==c['reference'],gain=new==c['reference']!=old,loss=old==c['reference']!=new)
        raw_rows.append(dict(n=n,old=old,new=new,old_assembled=assembled_old,new_assembled=assembled_new,reference=c['reference'],observation=obs))
    save(dest/'given_lk_score.json',dict(stats=raw_stats,rows=raw_rows,scope='128 supplied-clock LK ratings; machine-derived current parents, not reference shoulders or automatic exact score'))
    print('givenLK',dict(raw_stats),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};trace={};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        name=profiles[key]['profile'];model=models[name];fitted,kernel=candidates[name];head=fitted['model'];b=base[key];ds=market[key]
        assert m['cluster'] not in fitted['train_clusters'] and digest(ds)==m['sha']
        point=points['records'][f"{n}/{b['bar']}_{b['direction']}"]
        obs=bound_measure(Context.freeze(ds,b['bar'],b['direction'],point['parent']),kernel)
        proposed=pick(head,obs,b['grades']['lk']);changed=proposed!=b['grades']['lk'];check=not changed and not sentinel
        if changed or check:
            with candidate_scope(head,kernel):r=predict(dict(dataset=ds,sha256=m['sha']),model)
            assert (r['bar'],r['direction'],r['grades']['lk'])==(b['bar'],b['direction'],proposed)
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        trace[key]=dict(old=b['grades']['lk'],new=proposed,observation=obs,changed=changed,reused=not(changed or check))
        save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
