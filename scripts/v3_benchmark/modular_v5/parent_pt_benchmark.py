"""Market-only parent/PT continuity factor against version-pinned47-case control."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from unittest.mock import patch
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime_v2 import load,predict
from .parent_pt_reactions import select
from .parent_pairwise import hit
from core import teacher_v3_runtime as runtime


def run(study,source,out):
    dest=out/'父窗同PT历史反应';spec=read(dest/'spec.json');meta=read(study/'manifest.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');refs=read(study/'V5/连续性核验/开发父窗监督.json')
    models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    control=read(out/'active_research_control.json');assert control['variant']=='modular-pt-pool-direct-v2'
    baseline=read(Path(control['predictions']));cells=read(study/'full-visits-cells.json');old_select=runtime.select_structure
    cache={};traces={};active=None
    def selection(frozen,side):
        key=(active,frozen['sha256'],side)
        if key not in cache:
            original=old_select(frozen,side);new,trace=select(frozen,side,original,models[active].pt['selector'])
            if new['main'] and original['main']:
                assert new['main'][0]<=original['main'][0] and new['main'][1]==original['main'][1]
                assert new.get('rear')==original.get('rear')
            cache[key]=new;traces['/'.join(key)]=trace
        return cache[key]
    coordinates=Counter();coord_rows=[]
    for r in refs:
        n=r['n'];active=profiles[str(n)]['profile'];ctx=Context.freeze(market[str(n)],r['at'],r['side'])
        assert digest(ctx.dataset)==r['sha'] and r['cluster'] not in models[active].pt['train_sources']
        snap=dict(dataset=ctx.dataset,sha256=r['sha']);old=old_select(snap,r['side']);new=selection(snap,r['side'])
        x=bool(old['main'] and hit(old['main'],r));y=bool(new['main'] and hit(new['main'],r))
        coordinates.update(total=1,old=x,new=y,gain=y and not x,loss=x and not y,changed=old['main']!=new['main'])
        coord_rows.append(dict(n=n,input_sha=r['sha'],old=old['main'],new=new['main'],reference=[r['start'],r['end']],old_hit=x,new_hit=y))
    save(dest/'coordinate_score.json',dict(stats=coordinates,rows=coord_rows,scope='115 given-clock development parent coordinates only. Canonical-only hit does not reject explicitly acceptable alternative windows, e.g.32 K388..478.'))
    print('coordinate',dict(coordinates),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred);reuse_trace=[]
    for m in meta:
        n=m['n'];active=profiles[str(n)]['profile'];model=models[active];ds=market[str(n)];b=baseline[str(n)]
        if str(n) in pred:continue
        assert digest(ds)==m['sha'] and m['cluster'] not in model.pt['train_sources']
        requests={(b['bar'],b['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')};changed=[]
        for at,side in sorted(requests):
            ctx=Context.freeze(ds,at,side);snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset));old=old_select(snap,side);new=selection(snap,side)
            if old!=new:changed.append(dict(at=at,side=side,before=old['main'],after=new['main']))
        check=not changed and not sentinel
        if changed or check:
            with patch.object(runtime,'select_structure',selection):a=predict(dict(dataset=ds,sha256=m['sha']),model)
            assert (a['bar'],a['direction'])==(b['bar'],b['direction'])
            if check:
                assert (a['grades'],a['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'],replayed=True)
        else:pred[str(n)]={**b,'replayed':False}
        reuse_trace.append(dict(n=n,changed_requests=changed,reused=not(changed or check)))
        save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'selection_receipts.json',traces);save(dest/'reuse_equivalence_checks.json',reuse_trace)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
