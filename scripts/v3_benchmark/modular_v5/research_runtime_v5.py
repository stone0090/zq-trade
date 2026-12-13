"""Isolated research recipe5: accepted PT/context plus the frozen LK14 forest.

Recipe5 is not the production V5 release. Only market snapshots enter predict.
The LK estimator still covers A/B only, with the historical confidence and
C/S/missing-evidence backoff; other five heads remain compatibility heads.
"""
from dataclasses import dataclass
from pathlib import Path
import joblib
from .contracts import digest
from .audit import model_spec_digest, read
from .research_runtime_v4 import load as load_previous
from .lk_saved_candidate import load as load_kernel
from .lk_shallow_runtime import predict as predict_candidate

VERSION='modular-lk-shallow-v5'


@dataclass(frozen=True)
class LKResearchBundle:
    previous: object
    lk_model: object
    lk_kernel: object
    profile: str
    variant: str=VERSION


def load(study,profile):
    previous=load_previous(study,profile);folder=Path(study)/'V5/模块化研究/LK固定14事实浅层分级'
    saved=joblib.load(folder/f'{profile}.joblib');assert saved['spec_sha']==model_spec_digest(folder/'spec.json')
    assert set(saved['train_clusters'])==set(previous.original[0]['train_clusters'])
    _,kernel=load_kernel(study,profile)
    return LKResearchBundle(previous,saved['model'],kernel,profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned LK research bundle')
    result=predict_candidate(snapshot,bundle.previous,bundle.lk_model,bundle.lk_kernel)
    return {**result,'research_variant':VERSION}
