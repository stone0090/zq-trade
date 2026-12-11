"""Shared terminal normalization experiment, then full market-only assembly."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
import numpy as np
import joblib
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime import load,predict
from .parent_anchor import propose,anchored_descriptors,rank,select,arrays,descriptors
from .parent_pairwise import hit
from core import teacher_v3_runtime as runtime


def run(study,source,out):
    dest=out/'父窗同末端价框';spec=read(dest/'spec.json');trial=study/'V5/连续性核验'
    market=read(source/'读图行情.json');refs=read(trial/'开发父窗监督.json')
    meta=read(study/'manifest.json');profiles=read(study/'learned-events.json')
    data={};pairs={False:[],True:[]};old_select=runtime.select_structure
    for r in refs:
        n=r['n'];ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert digest(ctx.dataset)==r['sha']
        structure=old_select(dict(dataset=ctx.dataset,sha256=r['sha']),r['side'])
        pool=propose(ctx,structure)
        cache=read(trial/f'父窗排序回放/predictions/{n:03}.json')['entries'][f"{r['at']}_{r['side']}"]
        assert pool==cache['pool'] and cache['sha']==r['sha']
        data[n]=(ctx,pool,structure)
        for anchored,fn in [(False,descriptors),(True,anchored_descriptors)]:
            rows=[(p,fn(arrays(ctx.dataset['bars'],ctx.side),*p)) for p in pool]
            positive=[v for p,v in rows if v is not None and hit(p,r)]
            negative=[v for p,v in rows if v is not None and not hit(p,r)]
            for a in positive:
                for b in negative:pairs[anchored].append((n,r['cluster'],a-b))
    models={False:{},True:{}};fits={}
    for name in sorted({v['profile'] for v in profiles.values()}):
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        original=joblib.load(out/f'父窗同图偏好/{name}.joblib')['model']
        fits[name]={}
        for anchored in (False,True):
            examples=[v for n,g,v in pairs[anchored] if g in allowed]
            head=clone(original).fit([*examples,*[-v for v in examples]],[True]*len(examples)+[False]*len(examples))
            if not anchored:
                for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
                    for f in fields:assert np.array_equal(getattr(original[i],f),getattr(head[i],f)),(name,f)
            models[anchored][name]=head
            joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}-{int(anchored)}.joblib')
            fits[name][str(anchored)]=dict(pairs=len(examples),cases=len({n for n,g,v in pairs[anchored] if g in allowed}),exact_control_reproduction=not anchored)
    save(dest/'fit_verification.json',fits)
    coordinate=Counter();rows=[]
    for r in refs:
        n=r['n'];ctx,pool,structure=data[n];name=profiles[str(n)]['profile']
        assert r['cluster'] not in read(study/'profiles-visits'/f'{name}.json')['train_clusters']
        values={a:rank(ctx,pool,models[a][name],a) for a in (False,True)}
        x=bool(values[False]['chosen'] and hit(values[False]['chosen'],r));y=bool(values[True]['chosen'] and hit(values[True]['chosen'],r))
        coordinate.update(cases=1,old=x,new=y,gain=y and not x,loss=x and not y,old_top3=any(hit(v['span'],r) for v in values[False]['order'][:3]),new_top3=any(hit(v['span'],r) for v in values[True]['order'][:3]))
        rows.append(dict(n=n,old=values[False]['chosen'],new=values[True]['chosen'],reference=[r['start'],r['end']],old_hit=x,new_hit=y))
    assert coordinate['old']==18
    save(dest/'coordinate_score.json',dict(stats=coordinate,rows=rows,scope='Given assessment clock/direction, 115 development references, source-disjoint diagnostic only'))
    print('coordinates',dict(coordinate),flush=True)
    replay(study,source,out)


def replay(study,source,out):
    dest=out/'父窗同末端价框';spec=read(dest/'spec.json')
    market=read(source/'读图行情.json');meta=read(study/'manifest.json');profiles=read(study/'learned-events.json')
    models={False:{},True:{}}
    for anchored in (False,True):
        for name in sorted({r['profile'] for r in profiles.values()}):
            fitted=joblib.load(dest/f'{name}-{int(anchored)}.joblib')
            assert fitted['spec_sha']==digest(spec)
            assert set(fitted['train_clusters'])==set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
            models[anchored][name]=fitted['model']
    old_select=runtime.select_structure
    # Both new parent selectors receive exactly the same rear-containment rule.
    # Full replays recompute all six dimensions and the final-cutoff grouping.
    # No reference coordinates are consulted by select() or predict().
    bundles={n:load(study,n) for n in models[False]};control=read(out/'active_research_control.json')
    baseline=read(Path(control['predictions']));cells=read(study/'full-visits-cells.json')
    for anchored in (False,True):
        arm=dest/('shared' if anchored else 'dynamic');arm.mkdir(exist_ok=True)
        cache={};traces={};active=None
        def selection(frozen,side):
            key=(active,frozen['sha256'],side)
            if key not in cache:
                original=old_select(frozen,side)
                result,trace=select(frozen,side,original,models[anchored][active],anchored)
                rear=result.get('rear');main=result['main']
                assert not rear or not main or main[0]<rear[0]<=rear[1]<=main[1]
                cache[key]=result;traces['/'.join(key)]=trace
            return cache[key]
        checkpoint=arm/'partial_automatic_predictions.json'
        pred=read(checkpoint) if checkpoint.exists() else {}
        reused=[];invalidated=[]
        for n,v in list(pred.items()):
            name=profiles[n]['profile'];ds=market[n]
            requests={(v['bar'],v['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')}
            unchanged=True
            for at,side in requests:
                ctx=Context.freeze(ds,at,side);snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset))
                original=old_select(snap,side)
                previous,_=select(snap,side,original,models[anchored][name],anchored,min_count=9)
                current,_=select(snap,side,original,models[anchored][name],anchored,min_count=10)
                if previous!=current:unchanged=False
            if unchanged:reused.append(int(n))
            else:invalidated.append(int(n));del pred[n]
        save(arm/'checkpoint_reuse_audit.json',dict(reused=reused,invalidated=invalidated,
             criterion='All located-prefix and both final-cutoff directional selections unchanged under required10-bar validity guard'))
        with patch.object(runtime,'select_structure',selection):
            for m in meta:
                n=m['n'];active=profiles[str(n)]['profile'];bundle=bundles[active]
                if str(n) in pred:continue
                assert m['cluster'] not in bundle.original[0]['train_clusters']
                a=predict(dict(dataset=market[str(n)],sha256=m['sha']),bundle);b=baseline[str(n)]
                assert (a['bar'],a['direction'])==(b['bar'],b['direction'])
                pred[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'])
                save(arm/'partial_automatic_predictions.json',pred)
                if len(pred)%30==0:
                    save(arm/'partial_automatic_predictions.json',pred);print('arm',anchored,'processed',len(pred),flush=True)
        save(arm/'automatic_predictions.json',pred);save(arm/'selection_receipts.json',traces)
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];a=pred[str(n)];b=baseline[str(n)]
            x=score_case(b,cs);y=score_case(a,cs)
            for scope in ('all',m['split']):
                stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],
                    old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'])
            if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
        save(arm/'automatic_score.json',dict(stats=stats,changes=changes));print('automatic',anchored,dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    p.add_argument('--resume-replay',action='store_true')
    args=vars(p.parse_args());resume=args.pop('resume_replay')
    (replay if resume else run)(**args)
