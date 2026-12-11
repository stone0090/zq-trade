"""Fixed RBF classifier on unchanged source-heldout, case-balanced parent pairs."""
import argparse,hashlib,time
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.svm import SVC
from .audit import read,save
from .contracts import Context,digest
from .parent_pairwise import design,rank as linear_rank,hit
from .parent_margin_rank import rank
from .parent_case_weights import weights


def run(study,source,out):
    dest=out/'父窗每例等权RBF偏好';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    features=read(out/'父窗当前候选与排序核验/original_candidate_features.json');designs=read(out/'父窗当前候选与排序核验/training_designs.json');weightproof=read(out/'父窗成对训练每例等权/weights.json');prior={r['n']:r for r in read(out/'父窗成对训练每例等权/coordinate_score.json')['rows']};refs=read(study/'V5/连续性核验/开发父窗监督.json');refby={r['n']:r for r in refs};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta={r['n']:r for r in read(study/'manifest.json')};pairs=[];data={};checks=Counter()
    for row in features:
        n=row['n'];ref=refby[n];ctx=Context.freeze(market[str(n)],ref['at'],ref['side']);assert meta[n]['split']=='development' and digest(ctx.dataset)==row['input_sha']==ref['sha'];pool=[r['span'] for r in row['candidates']];observed=design(ctx,pool);assert [p for p,v in observed]==pool;np.testing.assert_array_equal([v for p,v in observed],[r['features'] for r in row['candidates']]);checks['cached_market_candidate_features_exact']+=1;data[n]=(ctx,pool)
        positive=[v for p,v in observed if hit(p,ref)];negative=[v for p,v in observed if not hit(p,ref)]
        for a in positive:
            for b in negative:pairs.append((n,ref['cluster'],a-b))
    models={};oldmodels={};training={};controls={};fits={}
    for name in sorted({p['profile'] for p in profiles.values()}):
        original_path=out/f'父窗成对训练每例等权/{name}.joblib';old=joblib.load(original_path)['model'];allowed=set(read(study/f'profiles-visits/{name}.json')['train_clusters']);subset=[(n,v) for n,g,v in pairs if g in allowed];examples=[v for n,v in subset];order=[n for n,v in subset];X=np.asarray([*examples,*[-v for v in examples]]);y=[True]*len(examples)+[False]*len(examples);w=weights(order);both=np.r_[w,w]
        assert digest(X.tolist())==designs[name]['X_sha'] and digest(y)==designs[name]['y_sha'] and order==designs[name]['positive_pair_case_order'];assert digest(both.tolist())==weightproof[name]['paired_weights_sha']
        repeated=clone(old).fit(X,y,**{old.steps[-1][0]+'__sample_weight':both})
        for i,fields in ((0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))):
            for f in fields:np.testing.assert_array_equal(getattr(old[i],f),getattr(repeated[i],f))
        controls[name]=dict(old_case_weighted_LR_scaler_coefficients_exact=True,X_sha=digest(X.tolist()),y_sha=digest(y),weight_sha=digest(both.tolist()),old_model_sha=hashlib.sha256(original_path.read_bytes()).hexdigest(),rows=len(y),features=X.shape[1],cases=len(set(order)))
        oldmodels[name]=old;training[name]=(X,y,both,allowed)
    save(dest/'original_fit_controls.json',controls)
    # Prove the generalized margin ordering on every existing held-out case
    # before any new nonlinear fit; no tolerance or ranking tie policy changed.
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];old=oldmodels[name];ctx,pool=data[n];direct=linear_rank(ctx,pool,old);margin=rank(ctx,pool,old);assert direct['chosen']==prior[n]['new']['chosen']==margin['chosen'],n;checks['linear_margin_chosen_control_exact']+=1
        checks['full_linear_margin_order_exact']+=[r['span'] for r in direct['order']]==[r['span'] for r in margin['order']]
    save(dest/'pre_fit_controls.json',checks);print('all old controls complete',dict(checks),flush=True)
    for name,(X,y,both,allowed) in training.items():
        old=oldmodels[name];path=dest/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model'];elapsed=saved['fit_seconds']
        else:
            print('fit kernel begin',name,len(y),flush=True);head=make_pipeline(clone(old[0]),SVC(**spec['svc_parameters']));head.fit(X,y,svc__sample_weight=both);elapsed=time.perf_counter()-start
            assert head[-1].fit_status_==0;joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),fit_seconds=elapsed),path)
        assert head[-1].fit_status_==0 and head[-1].get_params()==SVC(**spec['svc_parameters']).get_params()
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
        np.testing.assert_array_equal(head.classes_,old.classes_);models[name]=head;fits[name]=dict(rows=len(y),features=X.shape[1],cases=controls[name]['cases'],support_vectors=list(map(int,head[-1].n_support_)),iterations=list(map(int,head[-1].n_iter_)),fit_status=int(head[-1].fit_status_),fit_seconds=elapsed,scaler_exact=True,train_clusters=sorted(allowed),X_sha=controls[name]['X_sha'],y_sha=controls[name]['y_sha'],weight_sha=controls[name]['weight_sha']);save(dest/'fit_verification.json',fits);print('fit kernel done',name,round(elapsed,3),'s',fits[name]['support_vectors'],flush=True)
    path=dest/'partial_choices.json';choices=read(path) if path.exists() else {}
    for ref in refs:
        n=ref['n'];key=str(n)
        if key in choices:continue
        name=profiles[key]['profile'];assert ref['cluster'] not in training[name][3];ctx,pool=data[n];r=rank(ctx,pool,models[name]);choices[key]=dict(n=n,input_sha=ref['sha'],profile=name,old=prior[n]['new'],new=r);save(path,choices)
        if len(choices)%10==0:print('kernel evaluated',len(choices),'/115',flush=True)
    save(dest/'sealed_parent_choices.json',dict(rows=list(choices.values()),scope='Source-heldout market-only candidates at supplied clocks. No reference coords/grades passed to rank; uncalibrated margins, not probabilities.'))
    stats=Counter();rows=[]
    for ref in refs:
        c=choices[str(ref['n'])];old=c['old'];new=c['new'];x=hit(old['chosen'],ref);z=hit(new['chosen'],ref);stats.update(cases=1,pool=any(hit(v['span'],ref) for v in old['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in old['order'][:3]),new_top3=any(hit(v['span'],ref) for v in new['order'][:3]));rows.append(dict(**c,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==24 and stats['pool']==108
    save(dest/'coordinate_score.json',dict(stats=stats,rows=rows,checks=checks,full_insertion_gate=stats['new_chosen']>25,full_inference_performed=False,best_prior_anchor=25,scope='115 exposeddevelopment parent-coordinate proxy, not independent structure certification or automatic whole-case score; no validation-parent labels.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('kernel coordinates',dict(stats),'full gate',stats['new_chosen']>25,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
