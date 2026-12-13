"""Isolated recipe6: frozen A/B LK plus independent partial15 C evidence.

Recipe6 is internal V5 research, not a production release. C evidence only
vetoes A/B after qualification, using the existing actual downstream gates.
"""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import joblib
from .audit import model_spec_digest, read
from .contracts import digest
from .research_runtime_v5 import load as load_previous
from .lk_partial import FEATURES
from .lk_c_runtime import predict as predict_candidate

VERSION='modular-lk-c-evidence-v6'


@dataclass(frozen=True)
class CResearchBundle:
    previous: object
    C_model: object
    profile: str
    variant: str=VERSION


def load(study,profile):
    previous=load_previous(study,profile);folder=Path(study)/'V5/模块化研究/LK独立C浅层森林';saved=joblib.load(folder/f'{profile}.joblib')
    if saved['features']!=list(FEATURES) or saved.get('target')!='C_vs_nonC':raise ValueError('Expected partial15 C evidence, not another15-column model')
    assert saved['spec_sha']==model_spec_digest(folder/'spec.json');assert set(saved['train_clusters'])==set(previous.previous.original[0]['train_clusters'])
    classes=np.asarray(saved['model'].classes_)
    if classes.dtype.kind!='b' or set(classes.tolist())!={False,True}:raise ValueError('Expected boolean C-versus-nonC classes')
    return CResearchBundle(previous,saved['model'],profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned C research bundle')
    r=predict_candidate(snapshot,bundle.previous,bundle.C_model)
    return {**r,'research_variant':VERSION}
