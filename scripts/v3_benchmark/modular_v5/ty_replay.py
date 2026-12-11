"""Replay only inputs whose TY head output changed; reuse all other receipts."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .ty import PriorOnlyTYHead
from .lk_prelaunch import bundles
from v5_terminal_span import measure
from v5_witness_market_replay import infer


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'TY仅前置事实'
    if not (dest/'integration_spec.json').exists():raise ValueError('Freeze integration spec first')
    meta=read(study/'manifest.json');data=read(source/'读图行情.json');models=bundles(trial)
    profiles=read(study/'learned-events.json')
    baseline=read(trial/'父结构独立退离与前置否决/单路全库行情推理.json')
    altered={};trace={};sentinel=False;pred={}
    for name,(original,stop,pt) in models.items():
        fitted=joblib.load(dest/f'{name}.joblib')
        assert set(fitted['train_clusters'])==set(original[0]['train_clusters'])
        head=PriorOnlyTYHead(fitted['model'])
        altered[name]=(({**original[0],'ty':head},*original[1:]),stop,pt)
    for m in meta:
        n=m['n'];ds=data[str(n)];name=profiles[str(n)]['profile'];b=baseline[str(n)]
        assert digest(ds)==b['source_sha']==m['sha']
        assert m['cluster'] not in models[name][0][0]['train_clusters']
        ctx=Context.freeze(ds,b['bar'],b['direction']);assert digest(ctx.dataset)==b['entry_sha']
        observed=measure(ctx.dataset['bars'],ctx.side)
        old=str(models[name][0][0]['ty'].predict([observed['facts']])[0])
        new=str(altered[name][0][0]['ty'].predict([observed['facts']])[0])
        check=not sentinel and old==new
        if old!=new or check:
            a=infer(dict(dataset=ds,sha256=m['sha']),*altered[name])
            assert (a['bar'],a['direction'],a['entry_sha'])==(b['bar'],b['direction'],b['entry_sha'])
            assert all(a['grades'][d]==b['grades'][d] for d in ('dl','pt','lk','sf'))
            if check:
                assert (a['grades'],a['research_horizon'])==(b['grades'],b['research_horizon']);sentinel=True
            r=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'])
        else:r=dict(bar=b['bar'],direction=b['direction'],grades=b['grades'],group=b['research_horizon'])
        pred[str(n)]=r
        trace[str(n)]=dict(old_raw_ty=old,new_raw_ty=new,replayed=old!=new or check,
                           cache_equivalence_check=check,source_sha=m['sha'],entry_sha=b['entry_sha'])
        if len(pred)%40==0:
            save(dest/'partial_automatic_predictions.json',pred);print('processed',len(pred),flush=True)
    assert sentinel
    save(dest/'automatic_predictions.json',pred);save(dest/'cache_trace.json',trace)
    cells=read(study/'full-visits-cells.json');by=defaultdict(list)
    for c in cells:by[c['n']].append(c)
    stats=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];b=baseline[str(n)];r=pred[str(n)];x=score_case(b,by[n]);y=score_case(r,by[n])
        for scope in ('all',m['split']):
            stats[scope].update(cases=1,cells=len(by[n]),old_exact=x['exact'],new_exact=y['exact'],
                old_flat=x['correct'],new_flat=y['correct'],old_group=b['research_horizon']==m['group'],
                new_group=r['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],
                reused=not trace[str(n)]['replayed'])
        if b['grades']!=r['grades'] or b['research_horizon']!=r['group']:
            rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],old=b['grades'],new=r['grades'],
                             old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],
                             old_group=b['research_horizon'],new_group=r['group'],reference_group=m['group']))
    assert (stats['all']['old_exact'],stats['all']['old_flat'],stats['all']['old_group'])==(45,310,126)
    save(dest/'automatic_score.json',dict(stats=stats,changes=rows));print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
