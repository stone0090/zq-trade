"""Equal-case weights on the exact original linear pairwise parent design."""
import argparse
from collections import Counter
from pathlib import Path
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .parent_pairwise import rank,hit
from .parent_case_weights import weights


def run(study,source,out):
    dest=out/'父窗成对训练每例等权';spec=read(dest/'spec.json');verify_sources(spec)
    earlier=out/'父窗当前候选与排序核验';features=read(earlier/'original_candidate_features.json')
    proofs=read(earlier/'fit_verification.json');designs=read(earlier/'training_designs.json')
    refs=read(study/'V5/连续性核验/开发父窗监督.json');refby={r['n']:r for r in refs}
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    oldchoices={r['n']:r for r in read(out/'父窗同图偏好/coordinate_score.json')['rows']}
    pairs=[];data={}
    for r in features:
        n=r['n'];ref=refby[n];context=Context.freeze(market[str(n)],ref['at'],ref['side'])
        assert digest(context.dataset)==r['input_sha']==ref['sha']
        rows=[(v['span'],np.array(v['features'])) for v in r['candidates']]
        data[n]=(context,[p for p,v in rows]);positive=[v for p,v in rows if hit(p,ref)];negative=[v for p,v in rows if not hit(p,ref)]
        for a in positive:
            for b in negative:pairs.append((n,ref['cluster'],a-b))
    models={};fits={};weightrecords={}
    for name in sorted({p['profile'] for p in profiles.values()}):
        old=joblib.load(out/f'父窗同图偏好/{name}.joblib')['model']
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        subset=[(n,v) for n,g,v in pairs if g in allowed];examples=[v for n,v in subset];order=[n for n,v in subset]
        X=np.asarray([*examples,*[-v for v in examples]]);y=[True]*len(examples)+[False]*len(examples)
        assert proofs[name]['original_LR_scaler_and_coefficients_exact']
        assert digest(X.tolist())==designs[name]['X_sha'] and digest(y)==designs[name]['y_sha']
        assert order==designs[name]['positive_pair_case_order']
        w=weights(order);both=np.r_[w,w];assert np.isclose(both.sum(),len(y),rtol=1e-14)
        path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha'] in [digest(spec),*spec.get('prior_model_spec_digests',[])];head=saved['model']
        else:
            head=clone(old).fit(X,y,**{old.steps[-1][0]+'__sample_weight':both})
            joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),target='case_balanced_pairwise_parent_preference'),path)
        for a,b in zip(head,old):assert a.get_params()==b.get_params()
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
        models[name]=head;counts=Counter(order);masses={n:float(sum(v for k,v in zip(order,w) if k==n)*2) for n in counts};np.testing.assert_allclose(list(masses.values()),len(y)/len(counts),rtol=1e-14,atol=1e-14)
        fits[name]=dict(original_matrix_and_targets_and_order_exact=True,completed_original_LR_control_reused=True,scaler_unchanged=True,train_clusters=sorted(allowed),cases=len(counts),original_pairs=len(order),symmetric_rows=len(y),classifier_weight_sum=float(both.sum()),case_pair_count_min=min(counts.values()),case_pair_count_max=max(counts.values()))
        weightrecords[name]=dict(per_case_counts=counts,per_case_classifier_mass=masses,paired_weights_sha=digest(both.tolist()))
        print('fit weighted',name,len(counts),flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'weights.json',weightrecords)
    choices=[]
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];assert ref['cluster'] not in fits[name]['train_clusters'];context,pool=data[n]
        choices.append(dict(n=n,input_sha=ref['sha'],profile=name,old=oldchoices[n]['ranking'],new=rank(context,pool,models[name])))
    save(dest/'sealed_parent_choices.json',dict(rows=choices,scope='Only market features and source-heldout fitted linear heads at supplied clocks. Reference bounds not passed to rank().'))
    stats=Counter();rows=[]
    for r in choices:
        ref=refby[r['n']];x=hit(r['old']['chosen'],ref);z=hit(r['new']['chosen'],ref)
        stats.update(cases=1,pool=any(hit(v['span'],ref) for v in r['old']['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in r['old']['order'][:3]),new_top3=any(hit(v['span'],ref) for v in r['new']['order'][:3]))
        rows.append(dict(**r,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==18 and stats['pool']==108
    save(dest/'coordinate_score.json',dict(stats=stats,rows=rows,best_existing_anchored_score=25,scope='115 exposed development supplied-clock parent cases; no automatic six-grade/group score.'))
    verify_sources(spec);print('weighted coordinates',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
