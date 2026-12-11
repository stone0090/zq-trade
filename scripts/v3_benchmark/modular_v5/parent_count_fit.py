"""Corrected-pair RBF22 then single count23, exact old source/mass/scaler."""
import argparse,time,hashlib
from pathlib import Path
from copy import deepcopy
import joblib,numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.svm import SVC
from .audit import read,save
from .contracts import Context,digest
from .parent_evidence_training import paired_cases
from .parent_count_kernel import Frozen22PlusCountScaler,counts

DEST='父窗正确监督RBF与根数单因素'
ARMS=('C43_RBF22','C43_RBF23_count')


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def training(name,labels,summary,masses,market):
    cohort=summary['profile_cohorts'][name];eligible=set(cohort['ids']);cases=[];forward=[]
    for r in labels:
        if r['n'] not in eligible:continue
        assert r['cluster'] in cohort['allowed_clusters'] and r['trainable']
        pos=[v for v in r['candidates'] if v['evidence']['label']=='registered_positive']
        neg=[v for v in r['candidates'] if v['evidence']['label']=='explicit_negative']
        ctx=Context.freeze(market[str(r['n'])],r['at'],r['side']);assert digest(ctx.dataset)==r['input_sha']
        pc,nc=counts(ctx,[v['span'] for v in pos]),counts(ctx,[v['span'] for v in neg])
        forward.extend(float(a-b) for a in pc for b in nc)
        cases.append(dict(n=r['n'],positive=[v['features22'] for v in pos],negative=[v['features22'] for v in neg],mass=masses[name]['per_case_classifier_mass'][str(r['n'])]))
    X,y,w,ids=paired_cases(cases);extra=np.asarray([*forward,*[-v for v in forward]])
    assert len(cases)==cohort['cases'] and len(X)==len(extra) and extra.var()>0
    return X,np.c_[X,extra],y,w,ids,cases


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'fit_spec.json');spec_sha=digest(spec)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    labels=read(out/'父窗监督证据正负未知/candidate_labels.json')['records'];summary=read(out/'父窗监督证据正负未知/summary.json');masses=read(out/'父窗成对训练每例等权/weights.json');market=read(source/'读图行情.json');old=out/'父窗监督同样本全链对照';designs=read(old/'training_designs.json');oldmanifest=read(old/'model_manifest.json')['C_matched_explicit'];params=read(out/'父窗每例等权RBF偏好/spec.json')['svc_parameters'];assert params==spec['svc_parameters'];manifest={a:{} for a in ARMS};proof={}
    for name,cohort in summary['profile_cohorts'].items():
        X,X23,y,w,ids,cases=training(name,labels,summary,masses,market);d=designs['C_matched_explicit/'+name]
        assert (digest(X.tolist()),digest(y.tolist()),digest(w.tolist()),ids)==(d['X_sha'],d['y_sha'],d['weights_sha'],d['case_order'])
        oldref=oldmanifest[name];assert sha(oldref['path'])==oldref['sha256'];saved=joblib.load(oldref['path']);scaler=saved['model'][0];assert set(saved['train_clusters'])==set(cohort['allowed_clusters'])
        Z=scaler.transform(X);baseline_gamma=None
        for arm in ARMS:
            p=dest/arm/(name+'.joblib');effective=dict(params)
            if arm==ARMS[1]:effective['gamma']=baseline_gamma
            if p.exists():
                stored=joblib.load(p);assert stored['spec_sha']==spec_sha;model=stored['model'];assert model[-1].get_params()==SVC(**effective).get_params()
            else:
                start=time.perf_counter()
                transform=deepcopy(scaler) if arm==ARMS[0] else Frozen22PlusCountScaler(deepcopy(scaler)).fit(X23)
                values=Z if arm==ARMS[0] else transform.transform(X23)
                np.testing.assert_array_equal(values[:,:22],Z)
                classifier=SVC(**effective).fit(values,y,sample_weight=w);assert classifier.fit_status_==0
                model=make_pipeline(transform,classifier);stored=dict(model=model,spec_sha=spec_sha,train_clusters=sorted(cohort['allowed_clusters']),fit_seconds=time.perf_counter()-start)
                p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');joblib.dump(stored,tmp);tmp.replace(p)
            assert model[-1].fit_status_==0;np.testing.assert_array_equal(model.classes_,[False,True])
            original=model[0] if arm==ARMS[0] else model[0].frozen22
            for f in ('mean_','scale_','var_'):np.testing.assert_array_equal(getattr(original,f),getattr(scaler,f))
            np.testing.assert_array_equal(model[0].transform(X if arm==ARMS[0] else X23)[:,:22],Z)
            if arm==ARMS[0]:baseline_gamma=float(model[-1]._gamma)
            else:assert model[-1]._gamma==baseline_gamma
            manifest[arm][name]=dict(path=str(p),sha256=sha(p),train_clusters=sorted(cohort['allowed_clusters']))
            proof[arm+'/'+name]=dict(cases=len(cases),rows=len(y),features=model.n_features_in_,X22_sha=digest(X.tolist()),X23_sha=digest(X23.tolist()),y_sha=digest(y.tolist()),weights_sha=digest(w.tolist()),case_order=ids,per_case_mass={str(c['n']):float(w[np.asarray(ids)==c['n']].sum()) for c in cases},original22_scaler_exact=True,original22_transformed_bit_exact=True,gamma=float(model[-1]._gamma),fit_status=int(model[-1].fit_status_),fit_seconds=stored['fit_seconds'],support_vectors=model[-1].n_support_.tolist(),old_model_sha=oldref['sha256'])
            save(dest/'fit_verification.json',proof);save(dest/'model_manifest.json',manifest)
            print('corrected count fit',arm,name,len(cases),len(y),'gamma',model[-1]._gamma,'seconds',stored['fit_seconds'],flush=True)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    save(dest/'fits_complete.json',dict(new_heads=10,old_heads_refitted=0,actual_original_svc_parameters=params,all_controls_exact=True))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
