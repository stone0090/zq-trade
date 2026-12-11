"""Change original22 parent input to70, keeping the original weighted LR."""
import argparse,hashlib,time,warnings
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from sklearn.exceptions import ConvergenceWarning
from .audit import read,save
from .contracts import Context,digest
from .parent_pairwise import hit
from .parent_path_preference import features,rank_rows
from .parent_case_weights import weights


def run(study,source,out):
    dest=out/'父窗边界走势单因素';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    observed=read(out/'父窗边界走势事实准备/candidate_observations.json');refs=read(study/'V5/连续性核验/开发父窗监督.json');refby={r['n']:r for r in refs};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');old_controls=read(out/'父窗每例等权RBF偏好/original_fit_controls.json');old_designs=read(out/'父窗当前候选与排序核验/training_designs.json');weightproof=read(out/'父窗成对训练每例等权/weights.json');prior={r['n']:r for r in read(out/'父窗成对训练每例等权/coordinate_score.json')['rows']};pairs=[];data={};checks=Counter()
    assert observed['old_feature_count']==22 and observed['new_feature_count']==70
    for row in observed['records']:
        n=row['n'];ref=refby[n];ctx=Context.freeze(market[str(n)],row['at'],row['side']);assert digest(ctx.dataset)==row['input_sha']==ref['sha'] and ctx.key==row['context_key'];rows=[(r['span'],np.r_[r['original22'],r['path48']]) for r in row['candidates']];actual=features(ctx,[p for p,v in rows]);assert [p for p,v in actual]==[p for p,v in rows];np.testing.assert_array_equal([v for p,v in actual],[v for p,v in rows]);checks['all6273_runtime70vectors_exact']+=len(rows);data[n]=rows
        positive=[v for p,v in rows if hit(p,ref)];negative=[v for p,v in rows if not hit(p,ref)]
        for a in positive:
            for b in negative:pairs.append((n,ref['cluster'],a-b))
    models={};fits={};training={};oldmodels={}
    for name in sorted({p['profile'] for p in profiles.values()}):
        p=out/f'父窗成对训练每例等权/{name}.joblib';old=joblib.load(p)['model'];assert hashlib.sha256(p.read_bytes()).hexdigest()==old_controls[name]['old_model_sha'];assert old_controls[name]['old_case_weighted_LR_scaler_coefficients_exact'];allowed=set(read(study/f'profiles-visits/{name}.json')['train_clusters']);subset=[(n,v) for n,g,v in pairs if g in allowed];examples=[v for n,v in subset];order=[n for n,v in subset];X=np.asarray([*examples,*[-v for v in examples]]);y=[True]*len(examples)+[False]*len(examples);w=weights(order);both=np.r_[w,w]
        assert X.shape[1]==70 and digest(X[:,:22].tolist())==old_controls[name]['X_sha']==old_designs[name]['X_sha'];assert digest(y)==old_controls[name]['y_sha'] and digest(both.tolist())==old_controls[name]['weight_sha']==weightproof[name]['paired_weights_sha'];assert order==old_designs[name]['positive_pair_case_order']
        path=dest/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model'];elapsed=saved['fit_seconds'];warn=saved['warnings'];not_converged=saved['convergence_warning']
        else:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always',ConvergenceWarning);head=clone(old).fit(X,y,**{old.steps[-1][0]+'__sample_weight':both})
            elapsed=time.perf_counter()-start;warn=[dict(category=w.category.__name__,message=str(w.message)) for w in caught];not_converged=any(issubclass(w.category,ConvergenceWarning) for w in caught);joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),fit_seconds=elapsed,warnings=warn,convergence_warning=not_converged),path)
        for a,b in zip(head,old):assert a.get_params()==b.get_params()
        np.testing.assert_array_equal(head.classes_,old.classes_)
        for f in ('mean_','var_','scale_'):np.testing.assert_allclose(getattr(head[0],f)[:22],getattr(old[0],f),rtol=1e-12,atol=1e-12)
        models[name]=head;oldmodels[name]=old;training[name]=dict(X70_sha=digest(X.tolist()),X22_sha=digest(X[:,:22].tolist()),targets_sha=digest(y),weights_sha=digest(both.tolist()),positive_pair_case_order=order);fits[name]=dict(rows=len(y),features=70,cases=len(set(order)),train_clusters=sorted(allowed),fit_seconds=elapsed,iterations=list(map(int,head[-1].n_iter_)),converged=not not_converged and bool(np.all(head[-1].n_iter_<head[-1].max_iter)),warnings=warn,old_control_reused_after_matrix_target_weight_model_identity=True,first22_scaler_match1e12=True,parameters_unchanged=True);save(dest/'fit_verification.json',fits);print('fit path parent',name,len(y),round(elapsed,3),'s',fits[name]['iterations'],flush=True)
    save(dest/'training_designs.json',training);choices=[]
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];assert ref['cluster'] not in fits[name]['train_clusters'];rows=data[n];old=rank_rows([(p,v[:22]) for p,v in rows],oldmodels[name]);assert old['chosen']==prior[n]['new']['chosen'];checks['unchanged22_utility_rank_control_exact']+=1;choices.append(dict(n=n,input_sha=ref['sha'],profile=name,old=old,new=rank_rows(rows,models[name])))
    save(dest/'sealed_parent_choices.json',dict(rows=choices,scope='Source-heldout linear utility over original22 plus named48 market facts; no reference coordinates/grades passed to rank.'))
    stats=Counter();scored=[]
    for c in choices:
        ref=refby[c['n']];old=c['old'];new=c['new'];x=hit(old['chosen'],ref);z=hit(new['chosen'],ref);stats.update(cases=1,pool=any(hit(v['span'],ref) for v in old['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in old['order'][:3]),new_top3=any(hit(v['span'],ref) for v in new['order'][:3]));scored.append(dict(**c,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==24 and stats['pool']==108 and checks['all6273_runtime70vectors_exact']==6273
    go=stats['new_chosen']>25 and all(r['converged'] for r in fits.values());save(dest/'coordinate_score.json',dict(stats=stats,rows=scored,checks=checks,full_insertion_gate=go,all_solvers_converged=all(r['converged'] for r in fits.values()),full_inference_performed=False,best_prior_anchor=25,scope='115 exposeddevelopment parent-coordinate proxy only; no semantic certification or automatic137 acceptance.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('path parent coordinates',dict(stats),'full gate',go,'checks',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
