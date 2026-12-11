"""Only max_depth3 -> None on the frozen joint-letter partial15 design."""
import argparse
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .lk_partial import FEATURES
from .lk_joint_evaluation import run as evaluate


def run(study,source,out):
    dest=out/'LK联合分级深度单因素';spec=read(dest/'spec.json');verify_sources(spec);prior=out/'LK十五事实联合分级';proof=read(prior/'fit_verification.json');design=read(out/'LK独立C训练父窗对齐/training_designs.json');identity=read(prior/'training_identity.json');bundles={name:load(study,name) for name in design};models={};fits={}
    for name,cohorts in design.items():
        rows=cohorts['all_market'];X=np.asarray([list(r['market_observation']['facts'].values()) for r in rows]);y=[r['reference_lk'] for r in rows];saved=joblib.load(prior/f'{name}.joblib');old=saved['model'];assert proof[name]['binary_C_128_trees_scaler_and_probabilities_exact'];assert digest(X.tolist())==proof[name]['X_sha'] and digest(y)==proof[name]['letter_targets_sha'];assert [r['n'] for r in rows]==identity[name]['case_order'];assert tuple(saved['features'])==FEATURES;assert set(saved['train_clusters'])==set(clock_layers(bundles[name].previous.previous)[-1].original[0]['train_clusters'])
        assert old[-1].max_depth==3 and old[-1].min_samples_leaf==6
        path=dest/f'{name}.joblib'
        if path.exists():new=joblib.load(path);assert new['spec_sha']==digest(spec);head=new['model']
        else:
            head=clone(old).set_params(**{old.steps[-1][0]+'__max_depth':None}).fit(X,y)
            joblib.dump(dict(model=head,spec_sha=digest(spec),features=list(FEATURES),target='LK_joint_letters',train_clusters=saved['train_clusters']),path)
        params=old[-1].get_params();params['max_depth']=None;assert head[-1].get_params()==params and head[0].get_params()==old[0].get_params()
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(head[0],f),getattr(old[0],f))
        np.testing.assert_array_equal(head.classes_,old.classes_);models[name]=head;fits[name]=dict(rows=len(rows),classes=Counter(y),original_matrix_targets_order_and_C_control_reused=True,scaler_unchanged=True,sole_classifier_parameter_changed='max_depth3->None',tree_depths=Counter(t.tree_.max_depth for t in head[-1].estimators_));print('fit depth',name,len(rows),fits[name]['tree_depths'],flush=True)
    save(dest/'fit_verification.json',fits);evaluate(study,source,out,dest,bundles,models);verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
