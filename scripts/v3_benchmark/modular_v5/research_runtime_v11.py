"""Isolated recipe11: an input-restricted DL head can only add a C veto.

Clock, market structure, count cap, boundary guard and all other recipe10
heads/policies are unchanged. This empirical head does not certify a parent.
"""
from dataclasses import dataclass
from pathlib import Path
import joblib
import numpy as np
from .audit import model_spec_digest, read
from .contracts import digest
from .dl_feature_scope import keep,schema
from .dl_preserved_veto import predict as candidate_predict
from .research_runtime_v10 import load as load_previous

VERSION='modular-dl-retained-numerical-veto-v11'


@dataclass(frozen=True)
class DLResearchBundle:
    previous:object
    DL_model:object
    profile:str
    variant:str=VERSION


def load(study,profile):
    previous=load_previous(study,profile);base=previous.previous.previous.previous.previous.previous.original[0];folder=Path(study)/'V5/模块化研究/DL直接启动量与旧评级依赖';saved=joblib.load(folder/'no_both'/f'{profile}.joblib');keys=base['features'];indices=keep(keys,'no_both');names=schema(keys)
    if saved.get('policy')!='no_both' or saved.get('keep')!=list(indices) or saved['features']!=[names[i] for i in indices]:raise ValueError('Expected named DL input restriction')
    if saved['spec_sha']!=model_spec_digest(folder/'spec.json') or set(saved['train_clusters'])!=set(base['train_clusters']):raise ValueError('DL head provenance mismatch')
    model=saved['model']
    if model.n_features_in_!=66 or not np.array_equal(model.classes_,['C','S']):raise ValueError('Expected66-column C/S DL head')
    if model.get_params()!=base['grades']['dl'].get_params():raise ValueError('Frozen DL parameters changed')
    return DLResearchBundle(previous,model,profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned DL research bundle')
    result=candidate_predict(snapshot,bundle.previous,bundle.DL_model,'no_both')
    return {**result,'research_variant':VERSION,'DL_research_policy':'preserve_old_C_add_restricted_head_C','DL_structural_independence':'not_certified'}
