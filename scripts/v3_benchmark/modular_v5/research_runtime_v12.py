"""Isolated recipe12: numerical historical price evidence qualifies extra DL veto.

Keep recipe11's75 models and clock. A completed close-return bridge protects
only an old empirical S. It does not assign a parent onset or certify S.
"""
from dataclasses import dataclass
from .research_runtime_v11 import load as load_previous
from .dl_same_band_bridge import predict as candidate_predict

VERSION='modular-dl-numerical-band-bridge-v12'


@dataclass(frozen=True)
class BridgeResearchBundle:
    previous:object
    profile:str
    variant:str=VERSION


def load(study,profile):return BridgeResearchBundle(load_previous(study,profile),profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned DL bridge research bundle')
    result=candidate_predict(snapshot,bundle.previous,'close_bridge')
    return {**result,'research_variant':VERSION,'DL_structural_independence':'not_certified'}
