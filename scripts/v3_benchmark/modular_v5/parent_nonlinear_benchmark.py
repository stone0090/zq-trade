"""One fixed nonlinear estimator on the original parent pairwise design."""
import argparse
from collections import Counter
from pathlib import Path
import joblib,numpy as np
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import make_pipeline
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .parent_pairwise import design,rank as linear_rank,hit
from .parent_pairwise_nonlinear import rank


def run(study,source,out):
    dest=out/'父窗当前候选与排序核验';spec=read(dest/'nonlinear_spec.json');verify_sources(spec)
    trial=study/'V5/连续性核验';refs=read(trial/'开发父窗监督.json')
    meta={m['n']:m for m in read(study/'manifest.json')}
    profiles=read(study/'learned-events.json');market=read(source/'读图行情.json')
    previous={r['n']:r for r in read(out/'父窗同图偏好/coordinate_score.json')['rows']}
    pairs=[];data={};observed=[]
    for ref in refs:
        n=ref['n'];assert meta[n]['split']=='development'
        context=Context.freeze(market[str(n)],ref['at'],ref['side']);assert digest(context.dataset)==ref['sha']
        cached=read(trial/f'父窗排序回放/predictions/{n:03}.json')['entries'][f"{ref['at']}_{ref['side']}"]
        assert cached['sha']==ref['sha'];rows=design(context,cached['pool'])
        data[n]=(context,cached['pool']);observed.append(dict(n=n,input_sha=ref['sha'],candidates=[dict(span=p,features=v.tolist()) for p,v in rows]))
        positive=[v for span,v in rows if hit(span,ref)];negative=[v for span,v in rows if not hit(span,ref)]
        for a in positive:
            for b in negative:pairs.append((n,ref['cluster'],a-b))
    save(dest/'original_candidate_features.json',observed)
    models={};fits={};designs={}
    for name in sorted({p['profile'] for p in profiles.values()}):
        old=joblib.load(out/f'父窗同图偏好/{name}.joblib')['model']
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        examples=[v for n,group,v in pairs if group in allowed]
        X=np.asarray([*examples,*[-v for v in examples]]);y=[True]*len(examples)+[False]*len(examples)
        repeated=clone(old).fit(X,y)
        for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
            for field in fields:np.testing.assert_array_equal(getattr(old[i],field),getattr(repeated[i],field))
        path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=make_pipeline(clone(old[0]),RandomForestClassifier(**spec['forest_parameters'])).fit(X,y)
            joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),target='pairwise_parent_preference'),path)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],field),getattr(old[0],field))
        models[name]=(old,head);fits[name]=dict(original_LR_scaler_and_coefficients_exact=True,pairs=len(examples),symmetric_training_rows=len(y),features=X.shape[1],cases=len({n for n,g,v in pairs if g in allowed}),train_clusters=sorted(allowed))
        designs[name]=dict(X_sha=digest(X.tolist()),y_sha=digest(y),positive_pair_case_order=[n for n,g,v in pairs if g in allowed])
        print('fit',name,fits[name]['pairs'],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',designs)
    choices=[];controls=Counter()
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];old,head=models[name]
        assert ref['cluster'] not in fits[name]['train_clusters']
        context,pool=data[n];oldrank=linear_rank(context,pool,old);generalized_control=rank(context,pool,old)
        assert oldrank['chosen']==previous[n]['new']
        assert generalized_control['chosen']==oldrank['chosen'],n
        controls.update(old_linear_chosen_exact=1,mean_win_generalization_control_exact=1)
        choices.append(dict(n=n,input_sha=ref['sha'],profile=name,old=oldrank,new=rank(context,pool,head)))
    save(dest/'sealed_parent_choices.json',dict(rows=choices,scope='At supplied clocks, only frozen market candidate features and source-heldout fitted heads; no reference bounds or grades enter rank.'))
    save(dest/'controls.json',controls)
    stats=Counter();rows=[];refsby={r['n']:r for r in refs}
    for row in choices:
        n=row['n'];ref=refsby[n];old=row['old'];new=row['new'];x=hit(old['chosen'],ref);z=hit(new['chosen'],ref)
        stats.update(cases=1,pool=any(hit(v['span'],ref) for v in old['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in old['order'][:3]),new_top3=any(hit(v['span'],ref) for v in new['order'][:3]))
        rows.append(dict(**row,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==18 and stats['pool']==108
    save(dest/'nonlinear_coordinate_score.json',dict(stats=stats,rows=rows,
        best_existing_anchor_score=25,
        scope='115 already exposed development coordinate cases under source-disjoint profiles; no validation reference parent set. No six-grade or automatic score.'))
    verify_sources(spec);print('coordinate score',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
