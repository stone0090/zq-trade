"""Matched-case legacy/explicit-negative study; canonical count is diagnostic."""
import argparse,hashlib,time
from pathlib import Path
from collections import Counter,defaultdict
import joblib,numpy as np
from .audit import read,save
from .contracts import digest
from .parent_case_weights import weights
from .parent_path_preference import rank_rows
from .parent_evidence_training import paired_cases,fit_frozen_scaler

ARMS=('A_full_legacy','B_matched_legacy','C_matched_explicit')


def run(study,source,out):
    dest=out/'父窗监督同样本全链对照';spec=read(dest/'fit_spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    labels=read(out/'父窗监督证据正负未知/candidate_labels.json')['records'];summary=read(out/'父窗监督证据正负未知/summary.json');proofs=read(out/'父窗每例等权RBF偏好/original_fit_controls.json');designs=read(out/'父窗当前候选与排序核验/training_designs.json');masses=read(out/'父窗成对训练每例等权/weights.json');pools=read(out/'公共父窗候选仅行情生产器/market_pool_receipts.json')['records'];profiles=read(study/'learned-events.json');headmap={a:{} for a in ARMS};fits={};training={};manifest={a:{} for a in ARMS};pairs=[]
    for r in labels:
        pos=[np.asarray(v['features22']) for v in r['candidates'] if v['evidence']['canonical_hit']];neg=[np.asarray(v['features22']) for v in r['candidates'] if not v['evidence']['canonical_hit']]
        for a in pos:
            for b in neg:pairs.append((r['n'],r['cluster'],a-b))
    for name,cohort in summary['profile_cohorts'].items():
        oldpath=out/f'父窗成对训练每例等权/{name}.joblib';saved=joblib.load(oldpath);old=saved['model'];allowed=set(cohort['allowed_clusters']);assert set(saved['train_clusters'])==allowed and sha(oldpath)==proofs[name]['old_model_sha'];headmap['A_full_legacy'][name]=old;manifest['A_full_legacy'][name]=dict(path=str(oldpath),sha256=sha(oldpath))
        orig=[(n,v) for n,g,v in pairs if g in allowed];order=[n for n,v in orig];values=[v for n,v in orig];X=np.asarray([*values,*[-v for v in values]]);y=[True]*len(values)+[False]*len(values);w=weights(order);both=np.r_[w,w];assert digest(X.tolist())==proofs[name]['X_sha'] and digest(y)==proofs[name]['y_sha'] and digest(both.tolist())==proofs[name]['weight_sha'];assert order==designs[name]['positive_pair_case_order'];eligible=set(cohort['ids']);assert len(eligible)==cohort['cases'];cases_by_arm={}
        for arm in ARMS[1:]:
            cases=[]
            for r in labels:
                if r['n'] not in eligible:continue
                assert r['cluster'] in allowed and r['trainable'];pos=[v['features22'] for v in r['candidates'] if v['evidence']['label']=='registered_positive'];neg=[v['features22'] for v in r['candidates'] if not v['evidence']['canonical_hit']] if arm=='B_matched_legacy' else [v['features22'] for v in r['candidates'] if v['evidence']['label']=='explicit_negative'];mass=masses[name]['per_case_classifier_mass'][str(r['n'])];cases.append(dict(n=r['n'],positive=pos,negative=neg,mass=mass))
            cases_by_arm[arm]=cases
        assert [r['n'] for r in cases_by_arm[ARMS[1]]]==[r['n'] for r in cases_by_arm[ARMS[2]]]
        mass_by_arm={}
        for arm,cases in cases_by_arm.items():
            Z,t,wt,ids=paired_cases(cases);count=len(t)//2;mass_by_arm[arm]={n:float(sum(v for k,v in zip(ids,wt) if k==n)) for n in eligible}
            for r in cases:np.testing.assert_allclose(mass_by_arm[arm][r['n']],r['mass'],rtol=1e-12,atol=1e-12)
            if arm=='B_matched_legacy':
                indices=[i for i,n in enumerate(order) if n in eligible];np.testing.assert_array_equal(Z,np.r_[X[indices],X[np.asarray(indices)+len(order)]]);np.testing.assert_allclose(wt,np.r_[w[indices],w[indices]],rtol=1e-12,atol=1e-12)
            path=dest/arm/f'{name}.joblib';path.parent.mkdir(exist_ok=True);start=time.perf_counter()
            if path.exists():v=joblib.load(path);assert v['spec_sha']==digest(spec);head=v['model'];control=v['solver'];elapsed=v['fit_seconds']
            else:head,control=fit_frozen_scaler(old,Z,t,wt);elapsed=time.perf_counter()-start;joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec),solver=control,fit_seconds=elapsed),path)
            for a,b in zip(head,old):assert a.get_params()==b.get_params()
            for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
            np.testing.assert_array_equal(head.classes_,old.classes_);headmap[arm][name]=head;manifest[arm][name]=dict(path=str(path),sha256=sha(path));fits[arm+'/'+name]=dict(cases=len(cases),rows=len(t),features=22,represented_sources=len({r['cluster'] for r in labels if r['n'] in eligible}),allowed_clusters=sorted(allowed),total_mass=float(wt.sum()),fit_seconds=elapsed,solver=control,source_scaler_frozen_exact=True,parameters_exact=True);training[arm+'/'+name]=dict(X_sha=digest(Z.tolist()),y_sha=digest(t.tolist()),weights_sha=digest(wt.tolist()),case_order=ids,cases=[dict(n=r['n'],positive_count=len(r['positive']),negative_count=len(r['negative']),original_case_mass=r['mass']) for r in cases]);save(dest/'fit_verification.json',fits);print('fit parent evidence',arm,name,len(cases),len(t),'converged',control['converged'],flush=True)
        for n in eligible:np.testing.assert_allclose(mass_by_arm[ARMS[1]][n],mass_by_arm[ARMS[2]][n],rtol=1e-12,atol=1e-12)
    save(dest/'model_manifest.json',manifest);save(dest/'training_designs.json',training)
    choices={a:{} for a in ARMS};stats={a:Counter() for a in ARMS}
    for r in labels:
        n=r['n'];name=profiles[str(n)]['profile'];assert r['cluster'] not in summary['profile_cohorts'][name]['allowed_clusters'];actual=pools[str(n)];rows=[(v['span'],np.asarray(v['features22'])) for v in actual['facts']['candidates']];assert [p for p,v in rows]==[v['span'] for v in r['candidates']];assert [v.tolist() for p,v in rows]==[v['features22'] for v in r['candidates']];byspan={tuple(v['span']):v['evidence'] for v in r['candidates']}
        for arm in ARMS:
            result=rank_rows(rows,headmap[arm][name]);state=byspan[tuple(result['chosen'])];z=stats[arm];z.update(cases=1,canonical_hit=state['canonical_hit']);z[state['label']]+=1;choices[arm][str(n)]=dict(input_sha=r['input_sha'],ranking=result,chosen_evidence=state)
    assert stats['A_full_legacy']['canonical_hit']==24
    for arm in ARMS:save(dest/arm/'reference_parent_choices.json',choices[arm])
    save(dest/'reference_diagnostics.json',dict(stats=stats,actual_full_chain_required=all(v['solver']['converged'] for v in fits.values()),scope='115development registered-endpoint/evidence-state diagnostics only. Unknown is not wrong or good. No canonical threshold gates real182/601/182 evaluation. B/C use same source-case sets and original per-case mass.'))
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('parent evidence diagnostics',{a:dict(v) for a,v in stats.items()},'actual full required',all(v['solver']['converged'] for v in fits.values()),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
