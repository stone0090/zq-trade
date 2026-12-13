"""Isolated recipe10: market clock augmentation requires observed price evidence.

Reuse the entire recipe9 rating/parent/PT pipeline and five fixed source-
disjoint augmented clock heads. This module is not a production entry point.
"""
from dataclasses import dataclass
from pathlib import Path
import joblib
import numpy as np
from .audit import model_spec_digest, read
from .contracts import MARKET_KEYS,digest
from .clock_reaction_price_tie import FEATURE
from .clock_measured_gate import predict as predict_candidate
from .research_runtime_v9 import load as load_previous

VERSION='modular-observed-price-clock-v10'


@dataclass(frozen=True)
class ClockResearchBundle:
    previous:object
    clock_head:object
    profile:str
    variant:str=VERSION


def load(study,profile):
    previous=load_previous(study,profile);folder=Path(study)/'V5/模块化研究/入口几何反应价距离_单位化并列';saved=joblib.load(folder/f'{profile}.joblib')
    if saved.get('extra_feature')!=FEATURE or saved.get('missing')!='native_nan':raise ValueError('Expected named numeric-tie geometric-price clock head')
    head=saved['model'];base=previous.previous.previous.previous.previous
    if head.n_features_in_!=17 or np.asarray(head.classes_).tolist()!=[False,True]:raise ValueError('Expected17-column binary clock head')
    assert saved['spec_sha']==model_spec_digest(folder/'spec.json')
    assert set(saved['train_clusters'])==set(base.original[0]['train_clusters'])
    assert head.get_params()==base.original[0]['locator'].get_params()
    return ClockResearchBundle(previous,head,profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned observed-price clock bundle')
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:raise ValueError('Only frozen market input accepted')
    if digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen snapshot SHA mismatch')
    return {**predict_candidate(snapshot,bundle.previous,bundle.clock_head),'research_variant':VERSION}
