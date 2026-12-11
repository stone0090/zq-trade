"""A candidate-set likelihood objective on unchanged original22 parent facts."""
import argparse,hashlib,time
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_pairwise import hit,rank
from .parent_path_preference import rank_rows
from .parent_case_weights import weights
from .parent_set_loss import fit_cases


def run(study,source,out):
    dest=out/'父窗候选集合损失单因素';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];observed=read(out/'父窗当前候选与排序核验/original_candidate_features.json');refs=read(study/'V5/连续性核验/开发父窗监督.json');refby={r['n']:r for r in refs};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');proofs=read(out/'父窗每例等权RBF偏好/original_fit_controls.json');designs=read(out/'父窗当前候选与排序核验/training_designs.json');weightproof=read(out/'父窗成对训练每例等权/weights.json');prior={r['n']:r for r in read(out/'父窗成对训练每例等权/coordinate_score.json')['rows']};data={};pairs=[]
    for r in observed:
        n=r['n'];ref=refby[n];ctx=Context.freeze(market[str(n)],ref['at'],ref['side']);assert digest(ctx.dataset)==r['input_sha']==ref['sha'];rows=[(v['span'],np.asarray(v['features'])) for v in r['candidates']];data[n]=(ctx,rows);positive=[v for p,v in rows if hit(p,ref)];negative=[v for p,v in rows if not hit(p,ref)]
        for a in positive:
            for b in negative:pairs.append((n,ref['cluster'],a-b))
    models={};oldmodels={};fits={};training={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        oldpath=out/f'父窗成对训练每例等权/{name}.joblib';old=joblib.load(oldpath)['model'];assert hashlib.sha256(oldpath.read_bytes()).hexdigest()==proofs[name]['old_model_sha'] and proofs[name]['old_case_weighted_LR_scaler_coefficients_exact'];allowed=set(read(study/f'profiles-visits/{name}.json')['train_clusters']);subset=[(n,v) for n,g,v in pairs if g in allowed];examples=[v for n,v in subset];order=[n for n,v in subset];X=np.asarray([*examples,*[-v for v in examples]]);y=[True]*len(examples)+[False]*len(examples);w=weights(order);both=np.r_[w,w]
        assert digest(X.tolist())==proofs[name]['X_sha'] and digest(y)==proofs[name]['y_sha'] and digest(both.tolist())==proofs[name]['weight_sha'];assert order==designs[name]['positive_pair_case_order'];cases=[];case_records=[]
        for n in sorted(set(order)):
            ctx,rows=data[n];mask=[hit(p,refby[n]) for p,v in rows];mass=weightproof[name]['per_case_classifier_mass'][str(n)];cases.append(dict(values=np.asarray([v for p,v in rows]),positive=mask,weight=mass));case_records.append(dict(n=n,positive=mask,weight=mass,input_sha=refby[n]['sha']))
        assert np.isclose(sum(c['weight'] for c in cases),both.sum(),rtol=1e-12,atol=1e-12);path=dest/f'{name}.joblib';start=time.perf_counter()
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model'];receipt=saved['optimization'];elapsed=saved['fit_seconds']
        else:head,receipt=fit_cases(cases,old);elapsed=time.perf_counter()-start;joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),optimization=receipt,fit_seconds=elapsed),path)
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
        np.testing.assert_array_equal(head.classes_,old.classes_);assert head[-1].C==old[-1].C and head[-1].tol==old[-1].tol and head[-1].max_iter==old[-1].max_iter
        oldmodels[name]=old;models[name]=head;training[name]=dict(old_pairX_sha=digest(X.tolist()),old_pairy_sha=digest(y),old_weight_sha=digest(both.tolist()),cases=case_records,group_masks_sha=digest(case_records));in_sample=Counter()
        for c in case_records:
            n=c['n'];_,rows=data[n];a=rank_rows(rows,old);b=rank_rows(rows,head);x=hit(a['chosen'],refby[n]);z=hit(b['chosen'],refby[n]);in_sample.update(cases=1,old_hit=x,new_hit=z,gain=z and not x,loss=x and not z)
        fits[name]=dict(cases=len(cases),features=22,train_clusters=sorted(allowed),fit_seconds=elapsed,optimization=receipt,frozen_scaler_exact=True,original_pair_data_target_order_mass_control_exact=True,training_coordinate_diagnostic=in_sample);save(dest/'fit_verification.json',fits);print('fit set loss',name,round(elapsed,3),'s',receipt['iterations'],'success',receipt['success'],'training',dict(in_sample),flush=True)
    save(dest/'training_designs.json',training);choices=[];checks=Counter()
    for ref in refs:
        n=ref['n'];name=profiles[str(n)]['profile'];assert ref['cluster'] not in fits[name]['train_clusters'];ctx,rows=data[n];pool=[p for p,v in rows];old=rank_rows(rows,oldmodels[name]);assert old['chosen']==prior[n]['new']['chosen'];new=rank(ctx,pool,models[name]);cached=rank_rows(rows,models[name]);assert new==cached;checks['actual_market_rank_equals_cached22_rank']+=1;choices.append(dict(n=n,input_sha=ref['sha'],profile=name,old=old,new=new))
    save(dest/'sealed_parent_choices.json',dict(rows=choices,scope='Source-heldout market-only linear utility, training masks absent at runtime.'))
    stats=Counter();rows=[]
    for c in choices:
        ref=refby[c['n']];old=c['old'];new=c['new'];x=hit(old['chosen'],ref);z=hit(new['chosen'],ref);stats.update(cases=1,pool=any(hit(v['span'],ref) for v in old['order']),old_chosen=x,new_chosen=z,gain=z and not x,loss=x and not z,old_top3=any(hit(v['span'],ref) for v in old['order'][:3]),new_top3=any(hit(v['span'],ref) for v in new['order'][:3]));rows.append(dict(**c,reference=[ref['start'],ref['end']],old_hit=x,new_hit=z))
    assert stats['old_chosen']==24 and stats['pool']==108;go=stats['new_chosen']>25 and all(r['optimization']['success'] for r in fits.values());save(dest/'coordinate_score.json',dict(stats=stats,rows=rows,checks=checks,full_insertion_gate=go,full_inference_performed=False,scope='115 exposeddevelopment coordinate proxy, not semantic/automatic137 acceptance; raw linear utilities are not calibrated probabilities.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('set loss coordinates',dict(stats),'full gate',go,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
