"""Isolated recipe8: retain masked A/B observations with recipe7 C fixed."""
from dataclasses import dataclass
from pathlib import Path
import joblib
import numpy as np
from .audit import model_spec_digest, read
from .contracts import digest
from .lk_partial import FEATURES
from .research_runtime_v7 import load as load_previous
from .lk_ab_partial_runtime import predict as predict_candidate

VERSION='modular-lk-ab-market-partial-v8'


@dataclass(frozen=True)
class ABResearchBundle:
    previous: object
    AB_model: object
    profile: str
    variant: str=VERSION


def load(study,profile):
    previous=load_previous(study,profile);folder=Path(study)/'V5/模块化研究/LK当前市场AB部分观测对照'
    saved=joblib.load(folder/'partial15'/f'{profile}.joblib')
    if saved['features']!=list(FEATURES) or saved.get('target')!='A_vs_B' or saved.get('policy')!='partial15':
        raise ValueError('Expected named partial15 A/B retention model')
    classes=np.asarray(saved['model'].classes_)
    if classes.dtype.kind not in 'USO' or set(classes.tolist())!={'A','B'}:raise ValueError('Expected string A/B classes')
    assert saved['spec_sha']==model_spec_digest(folder/'spec.json')
    assert set(saved['train_clusters'])==set(previous.previous.previous.original[0]['train_clusters'])
    return ABResearchBundle(previous,saved['model'],profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned partial A/B bundle')
    return {**predict_candidate(snapshot,bundle.previous,bundle.AB_model,'partial15'),'research_variant':VERSION}
