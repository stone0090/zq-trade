"""Prepare source-pinned inference-only caches without refitting or reranking."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.svm import SVC
from .audit import read,save
from .contracts import Context,digest
from .parent_archived_rbf import ArchivedKernelRankings


def run(study,source,out):
    dest=out/'存量父窗RBF全链补验';spec=read(dest/'controls_spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();archive=out/'父窗每例等权RBF偏好';oldspec=read(archive/'spec.json');fits=read(archive/'fit_verification.json');fitcontrols=read(archive/'original_fit_controls.json');pre=read(archive/'pre_fit_controls.json');assert pre==dict(cached_market_candidate_features_exact=115,linear_margin_chosen_control_exact=115,full_linear_margin_order_exact=115);designs=read(out/'父窗当前候选与排序核验/training_designs.json');weights=read(out/'父窗成对训练每例等权/weights.json');manifest={};heads={};controls={}
    for name,fit in fits.items():
        p=archive/f'{name}.joblib';saved=joblib.load(p);head=saved['model'];oldpath=out/'父窗成对训练每例等权'/f'{name}.joblib';old=joblib.load(oldpath)['model'];allowed=read(study/'profiles-visits'/f'{name}.json')['train_clusters'];assert saved['spec_sha']==digest(oldspec) and set(saved['train_clusters'])==set(allowed)==set(fit['train_clusters']);assert head.n_features_in_==22 and np.array_equal(head.classes_,[False,True]) and head[-1].fit_status_==fit['fit_status']==0;assert head[-1].get_params()==SVC(**oldspec['svc_parameters']).get_params();assert fit['scaler_exact'] and fitcontrols[name]['old_model_sha']==sha(oldpath);assert fitcontrols[name]['X_sha']==fit['X_sha']==designs[name]['X_sha'] and fitcontrols[name]['y_sha']==fit['y_sha']==designs[name]['y_sha'] and fitcontrols[name]['weight_sha']==fit['weight_sha']==weights[name]['paired_weights_sha']
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
        manifest[name]=dict(path=str(p),sha256=sha(p),train_clusters=allowed);heads[name]=ArchivedKernelRankings(head,sha(p));controls[name]=dict(fit_status=0,scaler_exact=True,source_clusters_exact=True,original_X_y_weights_SHA_exact=True,rows=fit['rows'],cases=fit['cases'],support_vectors=fit['support_vectors'])
    features={r['n']:r for r in read(out/'父窗当前候选与排序核验/original_candidate_features.json')};pools=read(out/'公共父窗候选仅行情生产器/market_pool_receipts.json')['records'];refs={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};profiles=read(study/'learned-events.json');meta={m['n']:m for m in read(study/'manifest.json')};market=read(source/'读图行情.json');choices=read(archive/'sealed_parent_choices.json')['rows'];clean=[];counts=Counter()
    for r in choices:
        n=r['n'];ref=refs[n];m=meta[n];name=r['profile'];f=features[n];pool=pools[str(n)];assert name==profiles[str(n)]['profile'] and m['split']=='development' and m['cluster'] not in manifest[name]['train_clusters'];ctx=Context.freeze(market[str(n)],ref['at'],ref['side']);assert digest(ctx.dataset)==ref['sha']==r['input_sha']==f['input_sha'];assert pool['context_key']==ctx.key;rows=[(c['span'],c['features']) for c in f['candidates']];np.testing.assert_array_equal([s for s,v in rows],[c['span'] for c in pool['facts']['candidates']]);np.testing.assert_array_equal([v for s,v in rows],[c['features22'] for c in pool['facts']['candidates']]);origin=dict(predictions_path=str(archive/'sealed_parent_choices.json'),predictions_sha=sha(archive/'sealed_parent_choices.json'),record_sha=digest(r),feature_record_sha=digest(f),pool_receipt_sha=digest(pool))
        heads[name].add_prediction(r['input_sha'],ref['side'],rows,r['new'],origin);answer=heads[name].rank(dict(dataset=ctx.dataset,sha256=r['input_sha']),ref['side'],rows);assert answer==r['new'];clean.append(dict(profile=name,head_sha=manifest[name]['sha256'],input_sha=r['input_sha'],side=ref['side'],rows=[dict(span=s,features22=v) for s,v in rows],prediction=r['new'],origin=origin));counts.update(contexts=1,candidate_vectors=len(rows));counts[name]+=1
    assert counts['contexts']==115 and counts['candidate_vectors']==6273;assert sum(h.counts['archived_exact_inference'] for h in heads.values())==115 and sum(h.counts['new_kernel_inference'] for h in heads.values())==0
    save(dest/'model_manifest.json',manifest);save(dest/'source_controls.json',dict(models=controls,market_caches=counts,completed_kernel_rankings_reexecuted=0,models_refitted=0,scope='Archive provenance/closed pool identity/cache retrieval only.115registered-reference contexts are not automatic acceptance. Legacy noncanonical negative labels remain a limitation.'))
    save(dest/'inference_cache.json',dict(records=clean,scope='Archived model inference only. Runtime key=modelSHA+exactmarketSHA+side+completeorderedcandidatevectorSHA. No case ID, reference span, reference grade or expected clock in key/API. Origin hashes track provenance; not a lookup by study labels.'));verify();print('archived source/cache controls',dict(counts),'no refits/reranks',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
