"""Isolated recipe9: bind PT price objects and qualify retained-close evidence.

No production path imports this entry point. Reuse all recipe8 fitted models;
only market-derived PT proposals and the explicit protection checks change.
"""
from dataclasses import dataclass
from .contracts import MARKET_KEYS,digest
from .research_runtime_v8 import load as load_previous
from .pt_reaction_numeric import predict as predict_candidate

VERSION='modular-pt-object-bound-body-v9'


@dataclass(frozen=True)
class PTObjectResearchBundle:
    previous: object
    profile: str
    variant: str=VERSION


def load(study,profile):return PTObjectResearchBundle(load_previous(study,profile),profile)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned PT object bundle')
    if set(snapshot)!={'dataset','sha256'} or set(snapshot['dataset'])-MARKET_KEYS:raise ValueError('Only a frozen market snapshot is accepted')
    if digest(snapshot['dataset'])!=snapshot['sha256']:raise ValueError('Frozen snapshot hash mismatch')
    return {**predict_candidate(snapshot,bundle.previous),'research_variant':VERSION}
