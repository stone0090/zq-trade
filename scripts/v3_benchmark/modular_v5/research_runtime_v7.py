"""Recipe7: same inference geometry with a source-nested market-frame C head."""
from pathlib import Path
from dataclasses import replace
import numpy as np
import joblib
from .audit import model_spec_digest, read
from .contracts import digest
from .research_runtime_v6 import load as load_previous
from .lk_partial import FEATURES
from .lk_c_runtime import predict as predict_candidate

VERSION='modular-lk-c-market-training-v7'


def load(study,profile):
    previous=load_previous(study,profile);folder=Path(study)/'V5/模块化研究/LK独立C训练父窗对齐';saved=joblib.load(folder/'all_market'/f'{profile}.joblib')
    if saved['features']!=list(FEATURES) or saved.get('target')!='C_vs_nonC':raise ValueError('Expected named partial15 C model')
    assert saved['spec_sha']==model_spec_digest(folder/'spec.json');assert set(saved['train_clusters'])==set(previous.previous.previous.original[0]['train_clusters'])
    classes=np.asarray(saved['model'].classes_)
    if classes.dtype.kind!='b' or set(classes.tolist())!={False,True}:raise ValueError('Expected boolean C model')
    return replace(previous,C_model=saved['model'],variant=VERSION)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned market-trained C bundle')
    return {**predict_candidate(snapshot,bundle.previous,bundle.C_model),'research_variant':VERSION}
