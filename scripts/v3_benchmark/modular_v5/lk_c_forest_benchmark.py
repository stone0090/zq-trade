"""Only replace the unweighted C LR estimator by a fixed shallow forest."""
import argparse
from pathlib import Path
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestClassifier
from .audit import read,save
from .contracts import digest
from .lk_partial import FEATURES
from .lk_c_evaluation import run as evaluate


def run(study,source,out):
    dest=out/'LK独立C浅层森林';spec=read(dest/'spec.json')
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    design=read(out/'LK独立C否决输入盘点/training_designs.json');assert design['features']==list(FEATURES);heads={};fits={}
    for name,rows in design['profiles'].items():
        old=joblib.load(out/f'LK独立C经验先验对照/{name}.joblib');assert old['features']==list(FEATURES) and old['model'][-1].class_weight is None
        X=[list(r['observation']['facts'].values()) for r in rows];y=[r['target_C'] for r in rows];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=make_pipeline(clone(old['model'][0]),RandomForestClassifier(**spec['forest_parameters'])).fit(X,y);joblib.dump(dict(model=head,features=list(FEATURES),train_clusters=old['train_clusters'],spec_sha=digest(spec),target='C_vs_nonC'),path)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old['model'][0],field),getattr(head[0],field))
        heads[name]=head;fits[name]=dict(rows=len(rows),C=sum(y),nonC=len(y)-sum(y),scaler_exact=True,only_factor='Unweighted LR to fixed unweighted shallow forest');print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);evaluate(study,source,out,dest,heads)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
