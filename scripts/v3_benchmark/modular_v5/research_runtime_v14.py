"""Isolated recipe14: source-nested TY training, unchanged inference windows.

The experimental coordinate rankers are training dependencies only. Runtime
keeps recipe13's original market candidate producer and replaces its11-column
TY letter model. Formation and candidate independence remain unproven.
"""
from dataclasses import dataclass,replace
from pathlib import Path
import joblib,numpy as np
from .audit import model_spec_digest, read
from .contracts import digest
from .clock_cohort_coverage import clock_layers
from .research_runtime_v13 import load as prior_load,predict as prior_predict
from .ty import NAMES

VERSION='modular-ty-source-nested-grade-v14'

@dataclass(frozen=True)
class TYGradeResearchBundle:
    previous:object
    TY_model:object
    profile:str
    variant:str=VERSION

def load(study,profile):
    previous=prior_load(study,profile);folder=Path(study)/'V5/模块化研究/TY十二候选前置排序2x2';spec=read(folder/'spec.json');saved=joblib.load(folder/f'{profile}-matched-grade.joblib')
    assert saved['spec_sha'] in [model_spec_digest(folder/'spec.json', spec),*spec.get('prior_model_spec_digests',[])];assert saved['target']=='TY_letter' and saved['source_nested'] is True and saved['features']==list(NAMES);assert set(saved['train_clusters'])==set(clock_layers(previous.previous)[-1].original[0]['train_clusters']);model=saved['model']
    if model.n_features_in_!=11 or np.asarray(model.classes_).dtype.kind not in 'USO' or not np.array_equal(model.classes_,previous.TY_model.classes_):raise ValueError('Expected prior-only TY letter model, not coordinate or maturity classifier')
    return TYGradeResearchBundle(previous,model,profile)

def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned TY grade research bundle')
    r=prior_predict(snapshot,replace(bundle.previous,TY_model=bundle.TY_model))
    return {**r,'research_variant':VERSION,'TY_window_policy':'unchanged_inherited_market_selector','TY_training_policy':'source_nested_market_selected_training_observations','TY_maturity':'not_certified'}
