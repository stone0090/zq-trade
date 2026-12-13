"""Isolated recipe13: prior-only11 TY classifier on the complete recipe12.

59 whole-case hits (one gain/one loss), +2 scored cells and identical final groups in frozen
evaluation. The TY classifier cannot consume DN columns9/10/12. Its inherited
candidate/launch detector remains a separately documented limitation.
"""
from dataclasses import dataclass
from pathlib import Path
import joblib
from .audit import model_spec_digest, read
from .contracts import digest
from .research_runtime_v12 import load as previous_load
from .clock_cohort_coverage import clock_layers
from .ty_classifier import TYHead,predict as ty_predict

VERSION='modular-ty-prior-only-v13'

@dataclass(frozen=True)
class TYResearchBundle:
    previous:object
    TY_model:object
    profile:str
    variant:str=VERSION

def load(study,profile):
    previous=previous_load(study,profile);folder=Path(study)/'V5/模块化研究/TY固定观测分级器2x2';saved=joblib.load(folder/f'{profile}_prior11_LR_aligned.joblib')
    assert saved['spec_sha']==model_spec_digest(folder/'spec.json');assert saved['policy']=='prior11';assert set(saved['train_clusters'])==set(clock_layers(previous)[-1].original[0]['train_clusters']);TYHead(saved['model'],'prior11')
    return TYResearchBundle(previous,saved['model'],profile)

def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned TY research bundle')
    result=ty_predict(snapshot,bundle.previous,TYHead(bundle.TY_model,'prior11'))
    return {**result,'research_variant':VERSION,'TY_classifier_columns':'prior11_excludes_DN9_10_12','TY_candidate_independence':'not_certified'}
